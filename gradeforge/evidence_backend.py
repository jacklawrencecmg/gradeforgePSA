import os
from .worm_evidence import WormEvidence

def required():
    return bool(os.getenv("FLY_APP_NAME") or os.getenv("GRADEFORGE_ENV","").lower() in ("production","prod") or os.getenv("GRADEFORGE_WORM_REQUIRED")=="1")

def backend(write=False):
    if not required():return None
    import boto3
    bucket=os.environ["GRADEFORGE_WORM_BUCKET"]
    days=int(os.environ["GRADEFORGE_WORM_RETENTION_DAYS"])
    ingest=os.environ["GRADEFORGE_WORM_INGESTION_ROLE"]
    infer=os.environ["GRADEFORGE_WORM_INFERENCE_ROLE"]
    if not ingest or not infer or ingest==infer:raise ValueError("Distinct evidence roles required")
    role=ingest if write else infer
    creds=boto3.client("sts").assume_role(RoleArn=role,RoleSessionName="gemgrade-evidence")["Credentials"]
    client=boto3.client("s3",aws_access_key_id=creds["AccessKeyId"],
        aws_secret_access_key=creds["SecretAccessKey"],aws_session_token=creds["SessionToken"])
    return WormEvidence(client,bucket,days)

def validate_configuration():
    if required():
        for name in ("BUCKET","RETENTION_DAYS","INGESTION_ROLE","INFERENCE_ROLE"):
            if not os.getenv("GRADEFORGE_WORM_"+name):raise ValueError("Missing WORM configuration: "+name)
        if int(os.environ["GRADEFORGE_WORM_RETENTION_DAYS"])<1:raise ValueError("Invalid retention")
        if os.environ["GRADEFORGE_WORM_INGESTION_ROLE"]==os.environ["GRADEFORGE_WORM_INFERENCE_ROLE"]:raise ValueError("Distinct roles required")
