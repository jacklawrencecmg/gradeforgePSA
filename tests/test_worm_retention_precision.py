from datetime import datetime, timezone, timedelta
from io import BytesIO
import pytest
from gradeforge.worm_evidence import WormEvidence

class SecondPrecisionS3:
    def put_object(self, **kwargs):
        self.args = kwargs
        return {"VersionId": "v1"}

    def get_object(self, **kwargs):
        assert kwargs["VersionId"] == "v1"
        return {"VersionId": "v1", "ObjectLockMode": "COMPLIANCE",
                "ObjectLockRetainUntilDate": self.args["ObjectLockRetainUntilDate"].replace(microsecond=0),
                "Body": BytesIO(self.args["Body"])}

def test_retention_rounds_up_and_survives_second_precision():
    client = SecondPrecisionS3()
    backend = WormEvidence(client, "test", 30)
    before = datetime.now(timezone.utc)
    meta = backend.put(b"synthetic evidence")
    deadline = datetime.fromisoformat(meta["retain_until"])
    assert deadline.microsecond == 0
    assert deadline >= before + timedelta(days=30, minutes=10)
    assert backend.read(meta) == b"synthetic evidence"

def test_shortened_retention_still_rejected():
    client = SecondPrecisionS3()
    backend = WormEvidence(client, "test", 30)
    meta = backend.put(b"synthetic evidence")
    client.args["ObjectLockRetainUntilDate"] -= timedelta(seconds=1)
    with pytest.raises(ValueError, match="Insufficient retention"):
        backend.read(meta)
