"""Camera capability controls on the production upload form with browser streams."""
import pytest
from .test_photo_upload_lifecycle import chromium, static_url


@pytest.mark.parametrize("mode", ["native", "unavailable", "throws", "smaller", "unreadable", "stalled"])
def test_attach_original_or_frozen_frame(chromium, static_url, mode):
    from playwright.sync_api import expect
    page = chromium.new_page(viewport={"width": 375, "height": 800})
    try:
        page.goto(static_url, wait_until="domcontentloaded")
        page.evaluate("""mode=>{
          const canvas=document.createElement('canvas');
          canvas.width=640; canvas.height=800;
          const g=canvas.getContext('2d');
          setInterval(()=>{g.fillStyle='#303030';g.fillRect(0,0,640,800);},50);
          navigator.mediaDevices.getUserMedia=async({video})=>{
            window.requested=video;
            return canvas.captureStream(20);
          };
          window.ImageCapture=mode==='unavailable'?undefined:class {
            constructor(){if(mode==='throws')throw Error('unsupported');}
            getPhotoCapabilities(){return {imageWidth:{max:1600},imageHeight:{max:2000}};}
            async takePhoto(settings){
              window.settings=settings;
              if(mode==='stalled')return new Promise(()=>{});
              if(mode==='unreadable') return new Blob(['bad'],{type:'image/jpeg'});
              const sensor=document.createElement('canvas');
              sensor.width=mode==='smaller'?320:1600; sensor.height=mode==='smaller'?400:2000;
              sensor.getContext('2d').fillRect(0,0,sensor.width,sensor.height);
              window.original=await new Promise(resolve=>sensor.toBlob(resolve,'image/jpeg'));
              return window.original;
            }
          };
        }""", mode)
        page.locator(".gc-launch").first.click()
        page.locator("#gc-shoot").click()
        expect(page.locator("#gc-use")).to_be_visible(timeout=8000)
        page.locator("#gc-use").click()
        result = page.evaluate("""async()=>{
            const file=document.querySelector('#front_full').files[0];
            const bitmap=await createImageBitmap(file);
            const bytes=new Uint8Array(await file.arrayBuffer());
            const orig=window.original && new Uint8Array(await original.arrayBuffer());
            return {size:[bitmap.width,bitmap.height], report:window.scanCameraReport,
                    identical:!!orig && bytes.length===orig.length && bytes.every((x,i)=>orig[i]===x),
                    request:requested.width.ideal,settings:window.settings};
        }""")
        assert result["request"] == 3840
        assert result["report"]["video_width"] == 640
        if mode == "native":
            assert result["settings"] == {"imageWidth": 1600, "imageHeight": 2000}
            assert result["size"] == [1600, 2000] and result["identical"]
            assert result["report"]["still_width"] == 1600
        else:
            assert result["size"] == [640, 800]
            assert "still_width" not in result["report"]
    finally:
        page.close()
