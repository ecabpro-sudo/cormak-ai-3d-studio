# Cormak AI 3D Studio for Blender

Prepare models, concept images and video for a Blender project with the Cormak account you already use. Select a preset, review the maximum credit reservation, and import the finished file from job history.

Version 0.1.0 is a public preview. Local import and Asset Browser marking are available to everyone. Cloud generation is in a private Cormak pilot.

## Install

1. Download the versioned `cormak_ai_3d_studio-0.1.0.zip` built by this project.
2. In Blender 4.5 or newer, open **Preferences → Get Extensions**. Use the menu’s **Install from Disk** command and choose the ZIP.
3. Press **N** in the 3D View and open **Cormak**. You can import a local GLB and mark a selected object as an asset with Blender online access disabled.

Try the [offline bottle example](examples/) to verify import and Asset Browser marking.

For supported versions, remote installation, updates and login, see [Installation and operation](docs/INSTALL.md).

## Studio workflows

| Input | Output | Workflow |
| --- | --- | --- |
| Text, one photo, or two to four angles of one object | Textured GLB | Select a Meshy 7.1 preset and import its result into a separate collection. |
| Text or a selected image | PNG, JPEG or WebP | Open the downloaded image in Blender or apply it to a mesh’s base color. |
| Text or a saved Blender render | MP4 | Insert a finished clip into the Video Sequencer at the current frame. |

Cloud presets require an eligible Cormak account, purchased AI credits, and Blender online access. Availability depends on the presets enabled on Cormak. A queued job can be cancelled. A submitted job continues on the server and appears in job history when you reconnect.

[User guide](https://cormak.app/integrations/blender/docs?utm_source=blender_github&utm_medium=integration) · [Cormak](https://cormak.app/?utm_source=blender_github&utm_medium=integration) · [Changelog](CHANGELOG.md) · [Security](SECURITY.md)

## Development

The extension uses Blender’s native panels and Python standard library. It keeps HTTPS and OAuth outside Blender’s Python process. Only the Blender main thread edits scenes.

```sh
python3 -m unittest discover -s tests -v
python3 scripts/package.py --blender /path/to/blender --output dist/repository
CORMAK_BLENDER_EXE=/path/to/blender python3 tests/ci.py
```

The client code is GPL-3.0-or-later. Blender and Cormak are distinct products. Cloud generation is provided under [Cormak’s service terms](https://cormak.app/terms).
