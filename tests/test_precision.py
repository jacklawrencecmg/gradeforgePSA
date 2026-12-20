from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from gradeforge.cv.precision import geometry, texture, EXTRA, measure, TEXTURE
from gradeforge.precision import fuse, registry


def test_optical_controls():
    rng=np.random.default_rng(17)
    x=rng.integers(35,220,(128,192),dtype=np.uint8)
    image=np.stack([np.roll(x,-1,1),x,np.roll(x,2,1)],axis=2)
    mask=np.ones_like(x,bool)
    raw=texture(image,mask)
    assert set(raw)==set(TEXTURE)
    assert raw["red_green_edge_shift"]==2 and raw["blue_green_edge_shift"]==-1
    blur=texture(cv2.GaussianBlur(image,(13,13),2),mask)
    for k in ("pair_contrast","ridge_response_p95","haar_detail_mad"):
        assert raw[k]>blur[k]
    assert not texture(image,~mask)
    assert not texture(image*0,mask)
    assert "pair_correlation" not in texture(np.full_like(image,120),mask)
    assert {r["id"] for r in registry()}==set(EXTRA)
    row={}
    measure(row,TEXTURE,texture,image,mask)
    assert all(x["status"]=="measured" for x in row["diagnostics"].values())


def test_projection_and_unmeasurable_centering():
    det=SimpleNamespace(quad=[[0,0],[50,0],[50,100],[0,100]])
    g=geometry(det,{"measurable":False},[100,200])
    assert g["card_frame_fraction"]==.25
    assert g["max_angle_error"]==0 and g["opposite_width_ratio"]==1
    assert "border_top" not in g


def test_only_matching_distinct_registered_same_side_signals():
    def view(role,dx=0,**kw):
        return dict(role=role, usable=True,side="front",resolution=[100,100],
                    quality_index=.9,sha256=role,
                    view_to_card=[[1,0,dx],[0,1,0],[0,0,1]],
                    local_inspection={"candidates":[dict(box_normalized=[.2-dx/100,.2,.1,.1],
                        response=.6,kind="dark",linear_shape=True)]},**kw)
    rows=[view("primary"),view("macro1",10),view("light1",-2),view("light2",duplicate_of="primary"),
          dict(view("other"),side="back"),dict(view("wrong"),usable=False),dict(view("copy"),sha256="primary")]
    g,=fuse("front",rows)
    assert set(g["views"])=={"primary","macro1","light1"}
    assert g["views"]["macro1"]["source_box_px"]==[10,20,10,10]
    assert g["grade_effect"] is None
    assert not fuse("back",rows)
