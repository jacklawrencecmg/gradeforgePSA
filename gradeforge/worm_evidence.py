"""S3 compliance-mode evidence backend. Clients must use distinct IAM roles."""
import base64
import hashlib
from datetime import datetime, timezone, timedelta

class WormEvidence:
    def __init__(self, client, bucket, minimum_retention_days):
        if not bucket or type(minimum_retention_days) is not int or minimum_retention_days<1:
            raise ValueError("Explicit retention policy required")
        self.client=client
        self.bucket=bucket
        self.days=minimum_retention_days

    def put(self,data):
        data=bytes(data)
        sha=hashlib.sha256(data).hexdigest()
        until=datetime.now(timezone.utc)+timedelta(days=self.days,minutes=10)
        # S3 retention timestamps can be returned at whole-second precision.
        # Round UP before writing and sealing the manifest; never shorten retention.
        if until.microsecond:
            until=until.replace(microsecond=0)+timedelta(seconds=1)
        response=self.client.put_object(Bucket=self.bucket,Key="evidence/"+sha,
            Body=data,ChecksumSHA256=base64.b64encode(bytes.fromhex(sha)).decode(),
            ObjectLockMode="COMPLIANCE",ObjectLockRetainUntilDate=until)
        version=response.get("VersionId")
        if not version or version=="null":raise ValueError("Versioned evidence required")
        return {"bucket":self.bucket,"sha256":sha,"bytes":len(data),"version_id":version,"retain_until":until.isoformat()}

    def read(self,meta):
        if meta.get("bucket")!=self.bucket:raise ValueError("Evidence bucket mismatch")
        sha=meta["sha256"]
        if len(sha)!=64 or any(ch not in "0123456789abcdef" for ch in sha):
            raise ValueError("Invalid digest")
        version=meta["version_id"]
        if not version or version=="null":raise ValueError("Unversioned evidence")
        expected=datetime.fromisoformat(meta["retain_until"])
        if expected<=datetime.now(timezone.utc):raise ValueError("Evidence retention expired")
        args=dict(Bucket=self.bucket,Key="evidence/"+sha,VersionId=version)
        response=self.client.get_object(**args)
        body=response["Body"]
        try:
            if response.get("VersionId")!=version or response.get("ObjectLockMode")!="COMPLIANCE":
                raise ValueError("Evidence is not compliance locked")
            until=response.get("ObjectLockRetainUntilDate")
            if until is None or until<expected:raise ValueError("Insufficient retention")
            data=body.read()
        finally:body.close()
        if len(data)!=meta["bytes"] or hashlib.sha256(data).hexdigest()!=sha:
            raise ValueError("Evidence digest mismatch")
        return data
