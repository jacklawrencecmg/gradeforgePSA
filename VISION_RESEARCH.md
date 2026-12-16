# Optional GemGradeIQ visual research runtime

The normal Fly.io image has no GPU and does not install these dependencies.
The existing grading and confidence logic remains unchanged. No external
inference service is contacted, and model files must be provisioned by the operator.

## Model installation and GPU execution
Use Python 3.12 in a separate environment. Install requirements.txt and
requirements-vision.txt. For CUDA, install matching CUDA-enabled PyTorch and
onnxruntime-gpu instead of the CPU ONNX Runtime package. Set
GRADEFORGE_VISION_DEVICE=cuda to require CUDA (otherwise auto chooses available GPU).
Set GRADEFORGE_VISION_MODELS to a local model directory and
GRADEFORGE_LOCAL_VISION=1 to enable model inspection. Keep disabled in the
CPU production service until capacity and latency tests pass.

Place licensed DINOv3 ViT and SAM3 Hugging Face snapshots, including safetensors,
processor and configuration files, under dinov3/ and sam3/. Access/accept model
licenses before obtaining weights. Inference uses local_files_only, no remote
code, and no automatic downloads. DINOv3 produces embeddings; SAM3 returns
prompted boxes and coarse masks, not validated defect classifications.

PatchCore and EfficientAD need card-specific normal-image training. Train using
Anomalib's Patchcore and EfficientAd models on rights-cleared, annotated normal
card regions from the training partition, stratified by finish and view type.
Export a trusted, fixed-shape ONNX wrapper with one float32 RGB NCHW input and
one spatial anomaly-map output, without postprocessing that erases the map.
Put model.onnx and manifest.json in patchcore/ or efficientad/. For example:
    {"schema":1,"architecture":"patchcore","size":[256,256],"mean":[0.485,0.456,0.406],"std":[0.229,0.224,0.225],"output":"anomaly_map"}
Size order is height,width. The values are illustrative; use the exact export
preprocessing and output name. A card_cnn/ export uses the same manifest contract
but architecture card_cnn and a single logit output. Only provision trusted models.
No placeholder weights are supplied. Missing weights are reported as unavailable;
an inference error is not silently converted to a successful score.

## Research and validation
Use the existing Dataset and Registry to collect verified pre-submission PSA
outcomes, freeze snapshots, assign physical-card partitions and evaluate a
locked test partition. Synthetic examples are not production evidence.
The quantum_research module implements a four-qubit classical statevector
feature map and fidelity kernel for offline comparison against classical kernels.
It is not a physical quantum computer or proof of a quantum advantage.

References:
- https://huggingface.co/docs/transformers/model_doc/dinov3
- https://huggingface.co/docs/transformers/model_doc/sam3
- https://anomalib.readthedocs.io/en/latest/markdown/guides/reference/deploy/

Before enabling any new model in scoring: measure defect recall, false-positive
rates, calibration, held-out grade accuracy by card type and finish, latency,
memory, and compare with the original engine. Do not promote without evidence.
