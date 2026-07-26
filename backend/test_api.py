import json
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin
import algorithm_service as service

server = service.ThreadingHTTPServer((service.HOST, service.PORT), service.Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()

def multipart(fields):
    boundary = "----AgroEmergencyTest"
    body = bytearray()
    for name, filename, data in fields:
        body.extend(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"; filename=\"{filename}\"\r\nContent-Type: image/tiff\r\n\r\n".encode())
        body.extend(data); body.extend(b"\r\n")
    body.extend(f"--{boundary}--\r\n".encode())
    return bytes(body), f"multipart/form-data; boundary={boundary}"

try:
    with tempfile.TemporaryDirectory() as tmp:
        transform = from_origin(108, 23, .001, .001)
        arrays = [("S1A_20260704_VV.tif", np.full((80, 80), -8, dtype="float32")), ("GF3_20260712_HH.tif", np.full((80, 80), -8, dtype="float32"))]
        arrays[1][1][20:60, 20:60] = -20
        files = []
        for filename, array in arrays:
            path = Path(tmp) / filename
            with rasterio.open(path, "w", driver="GTiff", height=80, width=80, count=1, dtype="float32", crs="EPSG:4326", transform=transform) as dst: dst.write(array, 1)
            files.append(path.read_bytes())
        data, content_type = multipart([("pre", arrays[0][0], files[0]), ("post", arrays[1][0], files[1])])
        request = urllib.request.Request(f"http://{service.HOST}:{service.PORT}/api/jobs", data=data, headers={"Content-Type": content_type}, method="POST")
        with urllib.request.urlopen(request) as response: job = json.load(response)
        for _ in range(50):
            with urllib.request.urlopen(f"http://{service.HOST}:{service.PORT}/api/jobs/{job['id']}") as response: state = json.load(response)
            if state["status"] in ("complete", "failed"): break
            time.sleep(.2)
        assert state["status"] == "complete", state
        assert state["metrics"]["polygon_count"] > 0
        assert state["metrics"]["area_hectares"] > 0
        assert any(item["format"] == "Shapefile ZIP" for item in state["outputs"])
        print("PASS", state["id"], state["metrics"])
finally:
    server.shutdown()
