"""Exercise the installed helper process without a provider or an account."""
import sys
import time

import addon_utils
import bpy

repo = sys.argv[sys.argv.index("--") + 1]
module = f"bl_ext.{repo}.cormak_ai_3d_studio"
plugin = addon_utils.enable(module)
assert plugin is not None
assert bpy.app.online_access
assert plugin.runtime.submit("offline_fixture_probe")
process = plugin.runtime.process
folder = plugin.runtime.directory.name
deadline = time.monotonic() + 8
while plugin.runtime.operation and time.monotonic() < deadline:
    plugin.runtime.poll()
    time.sleep(0.04)
assert plugin.runtime.error == "invalid_request", plugin.runtime.error
assert process.poll() is None
addon_utils.disable(module)
assert process.poll() is not None
assert not bpy.app.timers.is_registered(plugin.timer)
from pathlib import Path
assert not Path(folder).exists()
print("CORMAK: bundled Python helper, main-thread delivery, termination and temp cleanup passed")
