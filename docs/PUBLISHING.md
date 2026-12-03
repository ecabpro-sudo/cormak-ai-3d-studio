# Release ownership

The standalone source bundle is the public repository seed for `cormak-ai-3d-studio`. Set the repository description to “Generate models, images and video through Cormak from Blender.” Suggested topics after a verified pilot are `blender`, `blender-addon`, `blender-extension`, `text-to-3d`, `image-to-3d`, `ai-3d-generator`, `ai-video`, `3d-modeling`, and `cormak`.

The workflow builds downloadable artifacts and tests installed packages. Create a GitHub draft release for the manifest version, with the versioned ZIP, checksum and changelog. Publishing the release and hosting files require the release owner’s approval.

## Static repository

Generate the repository using `scripts/package.py`. Ship the versioned ZIP and matching checksum, `index.json` and `index.html` as static files under `/blender/extensions/`. Keep an archived snapshot of every index and its ZIP. Upload all new packages before replacing the index. On rollback, restore the previous index and keep the referenced archive online; installed clients may need to reinstall an earlier ZIP.

For Cormak App Pages, place the files in the next verified deployment candidate’s `web/public/blender/extensions/`. Follow the Cormak release continuity procedure so other sections remain available. Verify HTTPS, JSON and ZIP content types, ZIP SHA-256 and real Blender installation from the production index. Add a tested download URL and repository URL to the listing only after deployment. For a separate beta channel, use a separate repository URL and a deliberate version policy.

Public mirror and marketplace decisions are recorded in the Cormak maintainer’s launch materials. The official Blender Extensions catalog is outside the planned commercial distribution.
