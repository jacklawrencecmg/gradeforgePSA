"""Duplicate screening is not proof of physical identity."""
from PIL import Image, ImageOps
import re

def fingerprints(path):
    from io import BytesIO
    with Image.open(BytesIO(path) if isinstance(path,bytes) else path) as source:
        image=ImageOps.exif_transpose(source).convert("L")
        result=[]
        for angle in (0,90,180,270):
            pixels=list(image.rotate(angle,expand=True).resize((9,8),Image.Resampling.LANCZOS).getdata())
            bits=0
            for y in range(8):
                for x in range(8):
                    bits=(bits<<1)|int(pixels[y*9+x]>pixels[y*9+x+1])
            result.append(f"{bits:016x}")
        return result

def similar(a,b):
    return (int(a,16)^int(b,16)).bit_count()<=4

def initialize(c):
    c.execute("CREATE TABLE IF NOT EXISTS card_fingerprints(card_uid TEXT,analysis_id TEXT,side TEXT,hash TEXT,PRIMARY KEY(card_uid,analysis_id,side,hash))")
    c.execute("CREATE TABLE IF NOT EXISTS card_cert_history(cert TEXT PRIMARY KEY,card_uid TEXT NOT NULL)")
    for table in ("card_fingerprints","card_cert_history"):
        for op in ("UPDATE","DELETE"):
            c.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_no_{op.lower()} BEFORE {op} ON {table} BEGIN SELECT RAISE(ABORT,'immutable identity evidence'); END")

def reserve_cert(c,uid,cert):
    if not cert:return
    if not re.fullmatch(r"[0-9]{6,12}",cert):raise ValueError("Invalid PSA certification")
    cert=cert.lstrip("0") or "0"
    prior=c.execute("SELECT card_uid FROM card_cert_history WHERE cert=?",(cert,)).fetchone()
    if prior and prior[0]!=uid:raise ValueError("PSA certification previously associated with another card")
    if not prior:c.execute("INSERT INTO card_cert_history VALUES (?,?)",(cert,uid))

def screen(c,uid,aid,side,hashes):
    for r in c.execute("SELECT card_uid,hash FROM card_fingerprints WHERE card_uid<>? AND side=?",(uid,side)):
        if any(similar(h,r[1]) for h in hashes):
            raise ValueError("Potential duplicate physical card; independent identity review required")
    for h in set(hashes):
        c.execute("INSERT OR IGNORE INTO card_fingerprints VALUES (?,?,?,?)",(uid,aid,side,h))
