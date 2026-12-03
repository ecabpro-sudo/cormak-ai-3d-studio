# Install and update Cormak AI 3D Studio

## Install a local ZIP

Open **Edit → Preferences → Get Extensions** and choose **Install from Disk** from the menu. Select the versioned extension ZIP. Open the 3D View, press **N**, and choose **Cormak**. On macOS, Preferences is also available from the Blender application menu.

## Install from a remote repository

Add a Remote Repository in Blender’s Get Extensions settings. Use the URL provided by your release owner or tester, sync the repository, find **Cormak AI 3D Studio**, and choose **Install**. The production address is `https://app.cormak.app/blender/extensions/index.json`.

To install against a local copy, serve the generated `repository/` directory and supply its HTTP `index.json` URL. CI uses a private localhost instance and Blender’s own repository installer.

## Upgrade and remove

After a remote install, sync the same repository and apply the available update. After a ZIP install, use **Install from Disk** with the newer ZIP. Uninstall from Preferences and revoke the connection in [Cormak’s MCP settings](https://app.cormak.app/mcp). An asset you imported into a saved scene remains part of that scene. Preserve copies of downloaded files before removing the extension’s local asset directory.

## Connect and generate

Allow online access in Blender Preferences and choose **Sign In to Cormak**. Sign in or create an account in your browser and approve the requested scope. Return to Blender, select an eligible preset, request a price and confirm the maximum purchase-credit reservation. Results appear under **Jobs and Assets**. Open **Billing** to manage your Cormak credit balance.

On macOS you can opt into Keychain storage from the extension preferences before sign-in, then use **Reconnect from Keychain**. Other systems use a session and browser sign-in again after restarting Blender. Sign Out revokes access and removes the saved Mac credential.

Input references are supported PNG, JPEG and WebP files up to 2.25 MB. Use at least two distinct angles for multi-image reconstruction and put the front first. For a video reference, save the Blender render locally as an image, then pick the file. The current Blender video import inserts the clip at the playhead.

## Troubleshooting

- With online access disabled, use **Import Local GLB** under Jobs and Assets.
- If a submission times out, retry with the same job ID or reconnect and check job history before starting a replacement.
- Request a new quote after five minutes. The reserved amount is returned on a failed generation. An import issue can be retried using the original artifact.
- To see a loaded image, open an Image Editor and select it from the image picker.
- For account and cloud availability questions, contact support@cormak.app.
