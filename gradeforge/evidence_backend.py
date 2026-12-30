import os
from contextvars import ContextVar
from .worm_evidence import WormEvidence

def required():
    return bool(os.getenv("FLY_APP_NAME") or os.getenv("GRADEFORGE_ENV","").lower() in ("production","prod") or os.getenv("GRADEFORGE_WORM_REQUIRED")=="1")

_clients = ContextVar("publication_clients", default=None)


def evidence_task(fn, *args, **kwargs):
    """Scope role clients to one synchronous operation. Never cache evidence or decisions."""
    token = _clients.set({})
    try:
        return fn(*args, **kwargs)
    finally:
        _clients.reset(token)


def backend(write=False):
    if not required():
        return None
    clients = _clients.get()
    if clients is None:
        return _connect(write)
    if write not in clients:
        clients[write] = _connect(write)
    return clients[write]


def _connect(write):
    if not required():return None
    import boto3
    bucket=os.environ["GRADEFORGE_WORM_BUCKET"]
    days=int(os.environ["GRADEFORGE_WORM_RETENTION_DAYS"])
    ingest=os.environ["GRADEFORGE_WORM_INGESTION_ROLE"]
    infer=os.environ["GRADEFORGE_WORM_INFERENCE_ROLE"]
    if not ingest or not infer or ingest==infer:raise ValueError("Distinct evidence roles required")
    role=ingest if write else infer
    from botocore.config import Config
    config = Config(connect_timeout=5, read_timeout=20,
                    retries={"mode": "standard", "total_max_attempts": 2})
    session = boto3.session.Session()
    creds=session.client("sts", config=config).assume_role(RoleArn=role,RoleSessionName="gemgrade-evidence")["Credentials"]
    client=session.client("s3",config=config,aws_access_key_id=creds["AccessKeyId"],
        aws_secret_access_key=creds["SecretAccessKey"],aws_session_token=creds["SessionToken"])
    return WormEvidence(client,bucket,days)

def validate_configuration():
    if required():
        for name in ("BUCKET","RETENTION_DAYS","INGESTION_ROLE","INFERENCE_ROLE"):
            if not os.getenv("GRADEFORGE_WORM_"+name):raise ValueError("Missing WORM configuration: "+name)
        if int(os.environ["GRADEFORGE_WORM_RETENTION_DAYS"])<1:raise ValueError("Invalid retention")
        if os.environ["GRADEFORGE_WORM_INGESTION_ROLE"]==os.environ["GRADEFORGE_WORM_INFERENCE_ROLE"]:raise ValueError("Distinct roles required")
