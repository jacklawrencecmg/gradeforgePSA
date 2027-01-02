"""Reverse preflight compares originals without granting grading evidence."""
import cv2
from .synth import textured_side, photograph, encode


def test_flip_preserves_similar_reverse_but_rejects_recaptured_front(client):
    card, mask = textured_side(3)
    original = photograph(card, mask, scale=1., seed=3)
    front = encode(original)

    def check(data, reference=front):
        files = {"photo": ("back.jpg", data, "image/jpeg")}
        if reference:
            files["primary"] = ("front.jpg", reference, "image/jpeg")
        response = client.post("/api/photo/capture-check", data={"slot":"back_full"}, files=files)
        assert response.status_code == 200
        return response.json()

    for same in (front, encode(cv2.rotate(original, cv2.ROTATE_180)),
                 encode(photograph(card, mask, scale=1., seed=7, angle=-2))):
        decision = check(same)
        assert not decision["accepted"] and decision["reason_code"] == "duplicate_front"
        assert "Flip" in decision["reason"]
    # Even a similar layout can carry a different reverse-side text block.
    other = card.copy()
    cv2.rectangle(other, (400, 740), (550, 830), (30, 30, 30), -1)
    reverse = encode(photograph(other, mask, scale=1., seed=3))
    assert check(reverse)["accepted"]
    assert check(front, None)["accepted"]
    assert not check(front, b"invalid")["accepted"]
