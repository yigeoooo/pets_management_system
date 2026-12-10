import os
from pathlib import Path
from shutil import which
from subprocess import run
from threading import Thread

from PIL import Image
from werkzeug.serving import make_server


def test_two_users_through_compiled_pages(app, tmp_path):
    frontend = Path(__file__).resolve().parents[2] / "miniprogram"
    env = {**os.environ, "APP_ENV": "local", "API_ORIGIN": "http://127.0.0.1:5080"}
    run([which("npm") or "npm", "run", "build"], cwd=frontend, env=env, check=True, timeout=90)
    image = tmp_path / "pet.png"
    Image.new("RGB", (12, 10), "pink").save(image)
    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = Thread(target=server.serve_forever)
    thread.start()
    try:
        run(
            ["node", "--test", "tests/live.cjs"],
            cwd=frontend,
            env={
                **env,
                "TEST_ORIGIN": f"http://127.0.0.1:{server.server_port}",
                "TEST_PHOTO": str(image),
            },
            check=True,
            timeout=60,
        )
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
