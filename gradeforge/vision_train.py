"""Train an experimental image CNN on verified physical-card partitions.
No synthetic cards, no grade leakage, no automatic promotion. Optional torch.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
import cv2
from .dataset import Dataset
from .storage import Store
from .cv.detect import decode_image,detect_card,rectify
from .vision_runtime import _rgb,_device
from . import gem_model as gm
from . import evaluation as ev

SIZE=192
GATES={"train":(300,40),"val":(100,20),"test":(40,20)}


def require_partition(rows,partition):
    labels=[int(r["psa_grade"]==10) for r in rows]
    n,k=GATES[partition]
    if len(labels)<n or min(sum(labels),len(labels)-sum(labels))<k:
        raise ValueError(f"{partition}: needs {n} eligible physical cards and {k} per class after image filtering")
    if any(r.get("synthetic") or not r.get("eligible") or r.get("partition")!=partition for r in rows):
        raise ValueError("Ineligible or mispartitioned card")
    if len({r["card_uid"] for r in rows})!=len(rows):
        raise ValueError("Duplicate physical cards")
    return labels


def read_card(store,aid):
    views=[]
    for side in ("front","back"):
        path=store.original_path(aid,side,"primary")
        if path is None:
            return None
        data=path.read_bytes()
        image=decode_image(data)
        if image is None:
            return None
        det=detect_card(image)
        if not det.ok or det.card_width_px<600:
            return None
        rect,mask=rectify(image,det,1000)
        rgb,_=_rgb(rect,mask)
        view=cv2.resize(rgb,(SIZE,SIZE),interpolation=cv2.INTER_AREA)
        views.append((view.astype(np.float32)/127.5-1).transpose(2,0,1))
    return np.stack(views)


def rows_for(ds,snapshot,partition):
    manifest={m["card_uid"]:m for m in snapshot["manifest"] if m["partition"]==partition}
    rows=[]
    for row in ds.snapshot_rows(snapshot["id"],partition):
        uid=row["card_uid"]
        original=manifest.get(uid)
        # Verify frozen feature and analysis identifiers instead of trusting mutable rows.
        digest=hashlib.sha256(json.dumps(row["snapshot"],sort_keys=True).encode()).hexdigest()
        if not original or digest!=original["snapshot_sha"] or row["analysis_id"]!=original["analysis_id"]:
            raise ValueError("Frozen snapshot changed; abort")
        if row.get("eligible") and not row.get("synthetic"):
            rows.append(row)
    return rows


def model():
    import torch.nn as nn
    return nn.Sequential(nn.Conv2d(3,24,5,stride=2,padding=2),nn.BatchNorm2d(24),nn.ReLU(),
        nn.MaxPool2d(2),nn.Conv2d(24,48,3,padding=1),nn.BatchNorm2d(48),nn.ReLU(),
        nn.MaxPool2d(2),nn.Conv2d(48,96,3,padding=1),nn.BatchNorm2d(96),nn.ReLU(),
        nn.AdaptiveAvgPool2d((4,4)),nn.Flatten(),nn.Linear(96*16,128),nn.ReLU(),
        nn.Dropout(.2),nn.Linear(128,1))


def collect(ds,snapshot,partition):
    rows,images=[],[]
    for r in rows_for(ds,snapshot,partition):
        try:
            x=read_card(ds.store,r["analysis_id"])
        except (cv2.error,ValueError,OSError):
            x=None
        if x is not None:
            rows.append(r); images.append(x)
    labels=require_partition(rows,partition)
    return rows,np.stack(images),np.asarray(labels,np.float32)


def train(ds,output,epochs=12,seed=42):
    import torch
    from safetensors.torch import save_file
    # Train and validation only. Test is a separately authorized one-shot evaluation.
    if output.exists():
        raise FileExistsError("Use a new output directory for each candidate")
    torch.manual_seed(seed)
    snapshot=ds.create_snapshot("Image CNN candidate")
    tr,x,y=collect(ds,snapshot,"train")
    va,xv,yv=collect(ds,snapshot,"val")
    device=_device(torch)
    network=model().to(device)
    opt=torch.optim.AdamW(network.parameters(),lr=.0003,weight_decay=.01)
    criterion=torch.nn.BCEWithLogitsLoss()
    train_loader=torch.utils.data.DataLoader(torch.utils.data.TensorDataset(
        torch.from_numpy(x),torch.from_numpy(y)),batch_size=8,shuffle=True)
    val_loader=torch.utils.data.DataLoader(torch.from_numpy(xv),batch_size=8)
    best_loss=float("inf")
    best=None
    for _ in range(max(1,min(epochs,50))):
        network.train()
        for images,labels in train_loader:
            images,labels=images.to(device),labels.to(device)
            logits=network(images.flatten(0,1)).reshape(-1,2).mean(1)
            loss=criterion(logits,labels)
            opt.zero_grad();loss.backward();opt.step()
        network.eval()
        with torch.inference_mode():
            scores=torch.cat([network(z.to(device).flatten(0,1)).reshape(-1,2).mean(1).sigmoid().cpu()
                              for z in val_loader]).numpy()
        brier=float(np.mean((scores-yv)**2))
        if brier<best_loss:
            best_loss=brier
            best={k:v.detach().cpu().clone() for k,v in network.state_dict().items()}
    if best is None:
        raise RuntimeError("Training failed to produce a finite validation score")
    output.mkdir(parents=True,exist_ok=False)
    network.load_state_dict(best);network.cpu().eval()
    save_file(best,str(output/"weights.safetensors"))
    torch.onnx.export(network,torch.zeros(1,3,SIZE,SIZE),str(output/"model.onnx"),
                      input_names=["image"],output_names=["logit"],opset_version=17,dynamo=False)
    manifest={"schema":1,"architecture":"card_cnn","size":[SIZE,SIZE],"mean":[.5]*3,"std":[.5]*3,
              "output":"logit","snapshot_id":snapshot["id"],"snapshot_sha":snapshot["sha"],
              "train_count":len(tr),"validation_count":len(va),"validation_brier":best_loss,
              "weights_sha256":hashlib.sha256((output/"weights.safetensors").read_bytes()).hexdigest(),
              "onnx_sha256":hashlib.sha256((output/"model.onnx").read_bytes()).hexdigest(),
              "status":"experimental_unvalidated","seed":seed}
    (output/"manifest.json").write_text(json.dumps(manifest,indent=2))
    return manifest


def evaluate(ds,output):
    import torch
    from safetensors.torch import load_file
    manifest=json.loads((output/"manifest.json").read_text())
    snapshot=ds.get_snapshot(manifest["snapshot_id"])
    if not snapshot or snapshot["sha"]!=manifest["snapshot_sha"]:
        raise ValueError("Dataset snapshot mismatch")
    if hashlib.sha256((output/"weights.safetensors").read_bytes()).hexdigest()!=manifest["weights_sha256"]:
        raise ValueError("Model weights changed")
    report_path=output/"heldout_test.json"
    # Atomic exclusive marker records every test look, including an interrupted evaluation.
    with (output/"test_access.json").open("x") as f:
        json.dump({"snapshot_id":snapshot["id"],"weights_sha256":manifest["weights_sha256"]},f)
    rows,x,y=collect(ds,snapshot,"test")
    network=model()
    network.load_state_dict(load_file(str(output/"weights.safetensors")))
    network.eval()
    with torch.inference_mode():
        p=torch.cat([network(z.flatten(0,1)).reshape(-1,2).mean(1).sigmoid()
                     for z in torch.from_numpy(x).split(8)]).numpy()
    report={"snapshot_id":snapshot["id"],"weights_sha256":manifest["weights_sha256"],
            "n":len(rows),"metrics":gm.evaluate_predictions(y,p),
            "rules_comparison":ev.performance(rows,p,.5),
            "scope":"Internal held-out physical-card test, not external independent certification",
            "production_approved":False}
    report_path.write_text(json.dumps(report,indent=2,allow_nan=False))
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("train","evaluate"))
    parser.add_argument("--data-dir",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--epochs",type=int,default=12)
    args=parser.parse_args()
    ds=Dataset(Store(args.data_dir))
    result=train(ds,args.output,args.epochs) if args.action=="train" else evaluate(ds,args.output)
    print(json.dumps(result,indent=2,allow_nan=False))

if __name__=="__main__":
    main()
