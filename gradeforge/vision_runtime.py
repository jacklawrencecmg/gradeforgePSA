"""Optional local model runtime. No downloads, remote inference or grading override.
Model files are operator-provisioned. The stock Fly image leaves this disabled.
"""
from __future__ import annotations
import functools
import json
import os
from pathlib import Path
import threading
import time
import cv2
import numpy as np

MODELS=("dinov3","sam3","patchcore","efficientad","card_cnn")
LOCK=threading.Lock()


def enabled():
    return os.getenv("GRADEFORGE_LOCAL_VISION","").lower() in ("1","true","yes")


def _root():
    return Path(os.environ.get("GRADEFORGE_VISION_MODELS","/data/vision"))


def _device(torch):
    choice=os.getenv("GRADEFORGE_VISION_DEVICE","auto")
    if choice not in ("auto","cpu","cuda"):
        raise ValueError("Unsupported device")
    if choice=="cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA unavailable")
    return "cuda" if choice=="cuda" or (choice=="auto" and torch.cuda.is_available()) else "cpu"


@functools.lru_cache(maxsize=2)
def _transformer(name,path):
    import torch
    if name=="dinov3":
        from transformers import AutoModel,AutoImageProcessor
        processor=AutoImageProcessor.from_pretrained(path,local_files_only=True,trust_remote_code=False)
        model=AutoModel.from_pretrained(path,local_files_only=True,trust_remote_code=False,use_safetensors=True)
        if "dinov3" not in str(model.config.model_type).lower():
            raise ValueError("DINOv3 model required")
    else:
        from transformers import Sam3Model,Sam3Processor
        processor=Sam3Processor.from_pretrained(path,local_files_only=True)
        model=Sam3Model.from_pretrained(path,local_files_only=True,use_safetensors=True)
    device=_device(torch)
    return processor,model.to(device).eval(),device


def _rgb(image,mask):
    h,w=image.shape[:2]
    scale=min(1.,1024/max(h,w))
    size=(max(1,round(w*scale)),max(1,round(h*scale)))
    rgb=cv2.cvtColor(cv2.resize(image,size,interpolation=cv2.INTER_AREA),cv2.COLOR_BGR2RGB)
    valid=cv2.resize((mask>0).astype(np.uint8),size,interpolation=cv2.INTER_NEAREST)>0
    rgb[~valid]=127
    return rgb,valid


def _dino(rgb,path):
    import torch
    processor,model,device=_transformer("dinov3",str(path))
    inputs=processor(images=rgb,return_tensors="pt").to(device)
    with torch.inference_mode():
        output=model(**inputs)
        vector=getattr(output,"pooler_output",None)
        if vector is None:
            vector=output.last_hidden_state[:,0]
        vector=vector[0].detach().float().cpu().numpy()
    if not np.isfinite(vector).all():
        raise ValueError("Nonfinite embedding")
    return {"embedding":np.round(vector,5).tolist(),"dimensions":int(vector.size),
            "note":"Pretrained image representation, not a card-defect classifier."},device


def _sam(rgb,path):
    import torch
    processor,model,device=_transformer("sam3",str(path))
    # Text prompts generate hypotheses, not verified damage labels.
    prompts=("trading card","scratch","crease","chipped corner")
    results=[]
    for prompt in prompts:
        inputs=processor(images=rgb,text=prompt,return_tensors="pt").to(device)
        with torch.inference_mode():
            out=model(**inputs)
        result=processor.post_process_instance_segmentation(out,threshold=.5,mask_threshold=.5,
                   target_sizes=inputs["original_sizes"].tolist())[0]
        scores=result["scores"].detach().float().cpu().numpy()
        boxes=result["boxes"].detach().float().cpu().numpy()
        masks=result["masks"].detach().cpu().numpy()
        h,w=rgb.shape[:2]
        for k in np.argsort(scores)[-10:][::-1]:
            box=boxes[k]/np.array([w,h,w,h])
            if not np.isfinite(box).all() or not np.isfinite(scores[k]):
                continue
            grid=cv2.resize(masks[k].astype(np.float32).squeeze(),(16,16),interpolation=cv2.INTER_AREA)
            results.append({"prompt":prompt,"score":float(scores[k]),"box_xyxy_normalized":np.clip(box,0,1).tolist(),
                            "mask_grid":np.round(grid,3).tolist()})
    return {"candidates":results,"note":"Prompted segmentation; card damage labels require independent validation."},device


@functools.lru_cache(maxsize=3)
def _onnx(path):
    import onnxruntime as ort
    spec=json.loads((Path(path)/"manifest.json").read_text())
    if spec.get("schema")!=1 or spec.get("architecture")!=Path(path).name:
        raise ValueError("Invalid model manifest")
    size=spec["size"]
    if len(size)!=2 or not all(isinstance(n,int) and 32<=n<=1024 for n in size):
        raise ValueError("Invalid input dimensions")
    mean,std=np.asarray(spec["mean"],np.float32),np.asarray(spec["std"],np.float32)
    if mean.shape!=(3,) or std.shape!=(3,) or not np.isfinite(mean).all() or not np.isfinite(std).all() or np.any(std<=0):
        raise ValueError("Invalid normalization")
    choice=os.getenv("GRADEFORGE_VISION_DEVICE","auto")
    cuda="CUDAExecutionProvider" in ort.get_available_providers()
    if choice=="cuda" and not cuda:
        raise RuntimeError("CUDA execution provider unavailable")
    providers=["CUDAExecutionProvider","CPUExecutionProvider"] if cuda and choice!="cpu" else ["CPUExecutionProvider"]
    options=ort.SessionOptions()
    options.intra_op_num_threads=2
    session=ort.InferenceSession(str(Path(path)/"model.onnx"),sess_options=options,providers=providers)
    if len(session.get_inputs())!=1:
        raise ValueError("Single image tensor required")
    if spec["output"] not in [x.name for x in session.get_outputs()]:
        raise ValueError("Configured output missing")
    return session,spec,mean,std


def _exported(rgb,path):
    session,spec,mean,std=_onnx(str(path))
    h,w=spec["size"]
    data=(cv2.resize(rgb,(w,h),interpolation=cv2.INTER_AREA).astype(np.float32)/255.-mean)/std
    output=np.asarray(session.run([spec["output"]],{session.get_inputs()[0].name:data.transpose(2,0,1)[None].copy()})[0])
    if not np.isfinite(output).all():
        raise ValueError("Nonfinite inference output")
    if spec["architecture"]=="card_cnn":
        if output.size!=1:
            raise ValueError("Expected one CNN logit")
        value=float(output.ravel()[0])
        return {"logit":value,"score":float(1/(1+np.exp(-np.clip(value,-60,60)))),
                "note":"Uncalibrated experimental image-model score."},session.get_providers()[0]
    field=output.squeeze()
    if field.ndim!=2 or min(field.shape)<2:
        raise ValueError("Expected spatial anomaly map, not a scalar")
    field=cv2.resize(field.astype(np.float32),(16,16),interpolation=cv2.INTER_AREA)
    return {"anomaly_map":np.round(field,5).tolist(),"max_response":float(output.max()),
            "note":"Model-specific anomaly response, not a probability of damage."},session.get_providers()[0]


def inspect_models(image,mask):
    """One bounded-size view; serialized inference avoids concurrent GPU model loads."""
    if not enabled():
        return None
    if mask is None or image is None or not np.any(mask):
        return {"status":"unable_to_assess","reason":"No verified card region"}
    rgb,_=_rgb(image,mask)
    result={}
    with LOCK:
        for name in MODELS:
            path=_root()/name
            required=path/"config.json" if name in ("dinov3","sam3") else path/"model.onnx"
            if not required.is_file():
                result[name]={"status":"unavailable","reason":"Operator-provisioned model weights missing"}
                continue
            start=time.perf_counter()
            try:
                data,device=(_dino(rgb,path) if name=="dinov3" else _sam(rgb,path) if name=="sam3" else _exported(rgb,path))
                result[name]={"status":"evaluated","device":device,"seconds":round(time.perf_counter()-start,3),**data}
            except Exception as exc:
                result[name]={"status":"failed","reason":type(exc).__name__}
    return {"status":"experimental","models":result,"note":"Local-only model outputs are not used for grade or confidence."}

def readiness():
    """Read-only readiness; weights on disk do not prove that inference works."""
    import importlib.util
    result={}
    for name in MODELS:
        path=_root()/name
        required=("config.json",) if name in ("dinov3","sam3") else ("manifest.json","model.onnx")
        missing=[filename for filename in required if not (path/filename).is_file()]
        if name in ("dinov3","sam3") and not any(path.glob("*.safetensors")):
            missing.append("safetensors weights")
        result[name]={"status":"missing_artifacts" if missing else "artifacts_present_unverified",
                      "missing":missing}
    return {"enabled":enabled(),"device_preference":os.getenv("GRADEFORGE_VISION_DEVICE","auto"),
            "runtime_packages":{k:importlib.util.find_spec(k) is not None for k in ("torch","transformers","onnxruntime")},
            "models":result,"note":"Artifact readiness only. Run real inference on a controlled card before enabling; validation is separate."}


def main():
    import argparse
    p=argparse.ArgumentParser(description="Local vision readiness and real inference smoke test")
    p.add_argument("--image",type=Path)
    args=p.parse_args()
    if args.image is None:
        print(json.dumps(readiness(),indent=2))
        return
    if not enabled():
        raise SystemExit("Set GRADEFORGE_LOCAL_VISION=1 to opt in to local inference")
    from .cv.detect import decode_image,detect_card,rectify
    img=decode_image(args.image.read_bytes())
    if img is None:
        raise SystemExit("Could not decode photo")
    det=detect_card(img)
    if not det.ok:
        raise SystemExit("Card not detected")
    rect,mask=rectify(img,det,900)
    r=inspect_models(rect,mask)
    print(json.dumps(r,indent=2,allow_nan=False))
    if not r or any(m["status"]!="evaluated" for m in r.get("models",{}).values()):
        raise SystemExit(1)

if __name__=="__main__":
    main()
