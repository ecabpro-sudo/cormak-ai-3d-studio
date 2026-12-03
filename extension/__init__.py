"""Native Blender panels for Cormak's official integration API."""
from pathlib import Path
from uuid import uuid4
import sys

import bpy
from bpy.app.translations import pgettext_iface as tr
from bpy.props import BoolProperty, EnumProperty, IntProperty, PointerProperty, StringProperty

from .importers import apply_image, import_asset
from .runtime import redraw, runtime, timer
from .localization import TRANSLATIONS

SITE = "https://cormak.app/integrations/blender"
APP = "https://app.cormak.app"
ATTRIBUTION = "utm_source=blender_extension&utm_medium=integration"
PRESET_STRINGS = {}
PRESET_NUMBERS = {"none": 0}
ERRORS = {
    "online_access_disabled": "Blender online access is disabled.",
    "worker_unavailable": "Cormak’s network process could not start.",
    "certificate_validation_failed": "Cormak HTTPS could not be verified. Check your system’s trusted certificates.",
    "network_unavailable": "Connection interrupted. Try again.",
    "network_timeout": "Request timed out. Reconnect to check your jobs.",
    "service_unavailable": "Cormak is temporarily unavailable.",
    "studio_unavailable": "Cormak is temporarily unavailable.",
    "access_revoked": "Your Cormak session ended. Sign in again.",
    "invalid_reference": "Select a PNG, JPEG or WebP image up to 2.25 MB.",
    "reference_mismatch": "Choose the required number of reference images.",
    "insufficient_purchased_credits": "Your purchased credit balance is too low.",
    "quote_changed": "This quote changed or expired. Request a new quote.",
    "pricing_unavailable": "This preset is currently unavailable.",
    "ai_consent_required": "Review and accept AI data sharing in Cormak account settings.",
    "generation_limit_reached": "Your generation limit has been reached.",
    "spend_limit": "The integration’s spending limit has been reached.",
    "already_submitted": "Only queued jobs can be cancelled.",
    "invalid_asset": "This asset failed media validation.",
    "sign_in_timeout": "The browser sign-in timed out.",
    "access_denied": "The connection request was declined.",
    "select_mesh": "Select a mesh object first.",
    "rate_limit_reached": "Too many requests. Wait a moment and retry.",
}
STATUS = {state.lower(): state for state in ("Queued", "Starting", "Running", "Completed", "Failed", "Cancelled")}


def presets(_self, _context):
    items = [("none", "Choose a preset", "", 0)]
    for item in runtime.presets:
        options = item["options"]
        label = options["label"]
        description = f"{options['model']} · {item['kind'].upper()} · {options['input']}"
        key = item["id"]
        number = PRESET_NUMBERS.setdefault(key, len(PRESET_NUMBERS))
        # Keep dynamic strings and numeric IDs alive for Blender's enum storage.
        names = tuple(PRESET_STRINGS.setdefault(value, value) for value in (key, label, description))
        items.append((*names, number))
    return items


class CormakSettings(bpy.types.PropertyGroup):
    preset: EnumProperty(name="Preset", items=presets, options={"SKIP_SAVE"})
    prompt: StringProperty(name="Prompt", options={"SKIP_SAVE"}, maxlen=1800)
    front: StringProperty(name="Front / reference", subtype="FILE_PATH", options={"SKIP_SAVE"})
    back: StringProperty(name="Back", subtype="FILE_PATH", options={"SKIP_SAVE"})
    left: StringProperty(name="Left", subtype="FILE_PATH", options={"SKIP_SAVE"})
    right: StringProperty(name="Right", subtype="FILE_PATH", options={"SKIP_SAVE"})
    separate: BoolProperty(name="Import into a separate collection", default=True, options={"SKIP_SAVE"})


class CormakPreferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    remember: BoolProperty(name="Remember with macOS Keychain", default=False)

    def draw(self, context):
        layout = self.layout
        if sys.platform == "darwin":
            layout.prop(self, "remember")
            layout.label(text="This takes effect at the next sign-in.")
        layout.label(text=tr("Network access uses your Cormak account."), translate=False)
        layout.operator("cormak.link", text="Documentation", icon="HELP").target = "documentation"
        layout.operator("cormak.link", text="Manage connected apps", icon="PREFERENCES").target = "devices"


def settings(context):
    return context.window_manager.cormak_studio


def cache_dir():
    return bpy.utils.extension_path_user(__package__, path="assets", create=True)


def selected(context):
    preset_id = settings(context).preset
    return next((item for item in runtime.presets if item["id"] == preset_id), None)


class CormakLink(bpy.types.Operator):
    bl_idname = "cormak.link"
    bl_label = "Open Cormak in Browser"
    target: StringProperty(options={"SKIP_SAVE"})

    def execute(self, _context):
        if not bpy.app.online_access:
            self.report({"WARNING"}, tr(ERRORS["online_access_disabled"]))
            return {"CANCELLED"}
        paths = {
            "documentation": f"{SITE}/docs",
            "register": f"{APP}/integrations/blender/connect?signup=1",
            "billing": f"{APP}/billing",
            "devices": f"{APP}/mcp",
            "explore": SITE,
        }
        url = paths.get(self.target)
        if not url:
            return {"CANCELLED"}
        bpy.ops.wm.url_open(url=url + ("&" if "?" in url else "?") + ATTRIBUTION)
        return {"FINISHED"}


class CormakRequest(bpy.types.Operator):
    bl_idname = "cormak.request"
    bl_label = "Cormak Account or Job Action"
    action: StringProperty(options={"SKIP_SAVE"})
    job_id: StringProperty(options={"SKIP_SAVE"})
    page: IntProperty(default=0, min=0, options={"SKIP_SAVE"})

    def execute(self, context):
        action = self.action
        if action == "abort":
            runtime.close()
            redraw()
            return {"FINISHED"}
        if action == "quote" and selected(context):
            runtime.quote = None
            ok = runtime.submit(action, price_id=selected(context)["id"])
        elif action == "sync":
            ok = runtime.submit(action, offset=self.page)
            if ok:
                runtime.offset = self.page
        elif action == "cancel":
            ok = runtime.submit(action, id=self.job_id)
        elif action == "download":
            ok = runtime.submit(action, id=self.job_id, cache=cache_dir())
        elif action == "retry" and runtime.retry and runtime.account:
            user, params = runtime.retry
            ok = user == runtime.account["user_id"] and runtime.submit("start", **params)
        elif action == "sign_in":
            prefs = context.preferences.addons.get(__package__)
            ok = runtime.submit(action, remember=sys.platform == "darwin" and bool(prefs and prefs.preferences.remember))
        elif action in {"resume", "sign_out"}:
            ok = runtime.submit(action)
        else:
            ok = False
        return {"FINISHED"} if ok else {"CANCELLED"}


class CormakGenerate(bpy.types.Operator):
    bl_idname = "cormak.generate"
    bl_label = "Confirm Credit Reservation"
    bl_options = {"INTERNAL"}

    def invoke(self, context, _event):
        quote, preset = runtime.quote, selected(context)
        if not quote or not preset or quote["price_id"] != preset["id"] or runtime.retry:
            return {"CANCELLED"}
        options = preset["options"]
        config = settings(context)
        refs = []
        if options["input"] == "reference":
            refs = [config.front] if config.front else []
        elif options["input"] == "multi":
            refs = [path for path in (config.front, config.back, config.left, config.right) if path]
            if len(refs) < 2 or not config.front:
                refs = []
        if (not refs and options["input"] != "text") or (not config.prompt.strip() and options["input"] == "text"):
            self.report({"WARNING"}, tr(ERRORS["reference_mismatch"] if options["input"] != "text" else "Enter a prompt."))
            return {"CANCELLED"}
        self.provider = "Meshy" if preset["kind"] == "model3d" else "OpenRouter"
        self.credits = quote["credits"]
        self.params = {
            "id": str(uuid4()), "price_id": preset["id"], "version": quote["version"],
            "credits": self.credits, "ticket": quote["ticket"], "prompt": config.prompt.strip(),
            "references": [bpy.path.abspath(path) for path in refs],
        }
        return context.window_manager.invoke_props_dialog(self, width=420)

    def draw(self, _context):
        self.layout.label(text=tr("Maximum reservation: {count} purchased credits").format(count=self.credits), translate=False)
        self.layout.label(text=tr("Cormak sends your prompt and {count} selected images.").format(count=len(self.params["references"])), translate=False)
        self.layout.label(text=tr("Processing provider: {provider}").format(provider=self.provider), translate=False)
        self.layout.label(text=tr("Unused reserved credits return to your balance."), translate=False)

    def execute(self, _context):
        if not hasattr(self, "params") or not runtime.account or runtime.retry:
            return {"CANCELLED"}
        if runtime.submit("start", **self.params):
            runtime.retry = (runtime.account["user_id"], self.params)
            return {"FINISHED"}
        return {"CANCELLED"}


class CormakImport(bpy.types.Operator):
    bl_idname = "cormak.import_asset"
    bl_label = "Import Cormak Asset"
    bl_options = {"REGISTER", "UNDO"}
    filepath: StringProperty(subtype="FILE_PATH", options={"SKIP_SAVE"})
    local: BoolProperty(default=False, options={"SKIP_SAVE"})
    filter_glob: StringProperty(default="*.glb", options={"HIDDEN"})

    def invoke(self, context, _event):
        if runtime.asset and not self.local:
            return self.execute(context)
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        path, mime = (self.filepath, "model/gltf-binary") if self.filepath else (
            (runtime.asset["path"], runtime.asset["mime"]) if runtime.asset else ("", "")
        )
        try:
            import_asset(context, path, mime, settings(context).separate)
        except (ValueError, OSError, RuntimeError, TypeError, RecursionError):
            self.report({"ERROR"}, tr("The media could not be imported."))
            return {"CANCELLED"}
        return {"FINISHED"}


class CormakMarkAsset(bpy.types.Operator):
    bl_idname = "cormak.mark_asset"
    bl_label = "Mark Selected Object as Asset"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.active_object is not None and context.active_object.asset_data is None

    def execute(self, context):
        context.active_object.asset_mark()
        return {"FINISHED"}


class CormakMaterial(bpy.types.Operator):
    bl_idname = "cormak.image_material"
    bl_label = "Apply Image as Base Color"
    bl_options = {"REGISTER", "UNDO"}

    def invoke(self, context, _event):
        return context.window_manager.invoke_confirm(self, _event)

    def execute(self, context):
        if not runtime.asset or not runtime.asset["mime"].startswith("image/"):
            return {"CANCELLED"}
        try:
            apply_image(context, runtime.asset["path"])
        except (ValueError, RuntimeError, OSError) as error:
            self.report({"ERROR"}, tr(ERRORS.get(str(error), "The material could not be created.")))
            return {"CANCELLED"}
        return {"FINISHED"}


def action(layout, name, label, icon="NONE"):
    operator = layout.operator("cormak.request", text=label, icon=icon)
    operator.action = name
    return operator


class CormakPanelPlacement:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Cormak"


class CormakPanel(CormakPanelPlacement, bpy.types.Panel):
    bl_label = "Cormak AI 3D Studio"
    bl_idname = "CORMAK_PT_studio"

    def draw(self, _context):
        layout = self.layout
        if not bpy.app.online_access:
            layout.label(text=ERRORS["online_access_disabled"], icon="INFO")
        elif runtime.error:
            layout.label(text=ERRORS.get(runtime.error, "Request failed. Try again."), icon="ERROR")
        if runtime.operation:
            layout.label(text="Working…", icon="TIME")
            if runtime.operation == "sign_in":
                action(layout, "abort", "Cancel Sign In")
        if runtime.account:
            row = layout.row()
            account = runtime.account.get("display_name") or tr("Cormak Account")
            row.label(text=str(account)[:45], translate=False, icon="USER")
            layout.label(text=tr("Plan: {plan}").format(plan=str(runtime.account["plan"]).title()), translate=False)
            action(row, "sign_out", "Sign Out")
            layout.label(text=tr("Credits: {total} total · {purchased} purchased").format(
                total=runtime.account["credits"], purchased=runtime.account["purchased_credits"],
            ), translate=False)
            if not runtime.account.get("consent"):
                layout.label(text=ERRORS["ai_consent_required"], icon="INFO")
            layout.operator("cormak.link", text="Billing", icon="URL").target = "billing"
        elif not runtime.operation:
            action(layout, "sign_in", "Sign In to Cormak", "USER")
            prefs = bpy.context.preferences.addons.get(__package__)
            if sys.platform == "darwin" and prefs and prefs.preferences.remember:
                action(layout, "resume", "Reconnect from Keychain", "KEYINGSET")
            layout.operator("cormak.link", text="Create a Cormak Account").target = "register"
            layout.operator("cormak.link", text="Explore Features").target = "explore"
        layout.operator("cormak.link", text="Documentation", icon="HELP").target = "documentation"


class CormakGenerationPanel(CormakPanelPlacement, bpy.types.Panel):
    bl_label = "Cloud Generation"
    bl_idname = "CORMAK_PT_generation"
    bl_parent_id = "CORMAK_PT_studio"

    @classmethod
    def poll(cls, _context):
        return bool(runtime.account)

    def draw(self, context):
        layout = self.layout
        config = settings(context)
        if runtime.retry:
            action(layout, "retry", "Retry Submission with Same Job ID")
            if runtime.operation:
                return
        if not runtime.presets:
            layout.label(text="No generation presets are available.", icon="INFO")
            return
        layout.prop(config, "preset")
        preset = selected(context)
        if not preset:
            return
        mode = preset["options"]["input"]
        layout.prop(config, "prompt")
        if mode in {"reference", "multi"}:
            layout.prop(config, "front")
        if mode == "multi":
            for field in ("back", "left", "right"):
                layout.prop(config, field)
        controls = layout.column()
        controls.enabled = not runtime.operation and not runtime.retry and bpy.app.online_access
        action(controls, "quote", "Request Price", "FILE_TICK")
        if runtime.quote and runtime.quote["price_id"] == preset["id"]:
            controls.operator("cormak.generate", text=tr("Reserve up to {count} Credits").format(
                count=runtime.quote["credits"],
            ), translate=False)


class CormakHistoryPanel(CormakPanelPlacement, bpy.types.Panel):
    bl_label = "Jobs and Assets"
    bl_idname = "CORMAK_PT_history"
    bl_parent_id = "CORMAK_PT_studio"

    def draw(self, context):
        layout = self.layout
        config = settings(context)
        layout.prop(config, "separate")
        if runtime.asset:
            mime = runtime.asset["mime"]
            path = runtime.asset["path"]
            layout.label(text=Path(path).name, translate=False)
            label = "Import GLB" if mime == "model/gltf-binary" else "Load Image" if mime.startswith("image/") else "Insert into Video Sequencer"
            layout.operator("cormak.import_asset", text=label)
            layout.operator("wm.path_open", text="Open Local Asset Folder").filepath = str(Path(path).parent)
            if mime.startswith("image/"):
                layout.operator("cormak.image_material")
        layout.operator("cormak.import_asset", text="Import Local GLB", icon="IMPORT").local = True
        layout.operator("cormak.mark_asset", icon="ASSET_MANAGER")
        if not runtime.account:
            return
        nav = layout.row(align=True)
        action(nav, "sync", "Refresh", "FILE_REFRESH").page = runtime.offset
        if runtime.offset:
            action(nav, "sync", "Previous").page = max(0, runtime.offset - 50)
        if len(runtime.jobs) == 50:
            action(nav, "sync", "Next").page = runtime.offset + 50
        if not runtime.jobs:
            layout.label(text="No generation jobs on this page.")
        for job in runtime.jobs:
            box = layout.box()
            title = f"{job.get('price_id', job['kind'])} · {job['id'][:8]}"
            box.label(text=title, translate=False)
            state = job["state"]
            box.label(text=STATUS.get(state, "Unknown"))
            if state in {"queued", "starting", "running"}:
                progress = job.get("progress")
                if progress is not None:
                    box.progress(factor=progress / 100, text=f"{progress}%")
                box.label(text=tr("Reserved credits: {count}").format(count=job["credits_quoted"]), translate=False)
            else:
                box.label(text=tr("Charged credits: {count}").format(count=job["credits_charged"]), translate=False)
            if state == "completed":
                action(box, "download", "Download Asset", "IMPORT").job_id = job["id"]
            elif state == "queued":
                action(box, "cancel", "Cancel Queued Job").job_id = job["id"]


CLASSES = (
    CormakSettings, CormakPreferences, CormakLink, CormakRequest, CormakGenerate,
    CormakImport, CormakMarkAsset, CormakMaterial, CormakPanel, CormakGenerationPanel, CormakHistoryPanel,
)


def register():
    bpy.app.translations.register(__package__, TRANSLATIONS)
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.cormak_studio = PointerProperty(type=CormakSettings)
    bpy.app.timers.register(timer, persistent=True)


def unregister():
    if bpy.app.timers.is_registered(timer):
        bpy.app.timers.unregister(timer)
    runtime.close()
    del bpy.types.WindowManager.cormak_studio
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
    bpy.app.translations.unregister(__package__)
    PRESET_STRINGS.clear()
    PRESET_NUMBERS.clear()
    PRESET_NUMBERS["none"] = 0
