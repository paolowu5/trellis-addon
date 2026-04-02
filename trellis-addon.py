bl_info = {
    "name": "Trellis 3D Generator",
    "author": "Paolo A.",
    "version": (1, 0, 0),
    "blender": (3, 6, 0),
    "location": "View3D > Sidebar > Trellis",
    "description": "Generate 3D GLB from image using local Trellis server",
    "category": "Import-Export",
}

import bpy
import os
import sys
import subprocess
import threading
import tempfile
from bpy.props import StringProperty, FloatProperty, IntProperty, BoolProperty, EnumProperty, PointerProperty, CollectionProperty
from bpy.types import Panel, Operator, PropertyGroup, Image, AddonPreferences


class TrellisAddonPreferences(AddonPreferences):
    bl_idname = __name__

    server_bat_path: StringProperty(
        name="Trellis Start Script",
        subtype='FILE_PATH',
        description="Path to the .bat or .py that launches Trellis",
    )


def _add_user_site_to_path():
    import site
    user_site = site.getusersitepackages()
    if user_site not in sys.path:
        sys.path.append(user_site)


def ensure_hw_libs():
    _add_user_site_to_path()
    missing = []
    try:
        import psutil
    except ImportError:
        missing.append("psutil")
    try:
        import pynvml
    except ImportError:
        missing.append("pynvml")
    if missing:
        python_exe = sys.executable
        subprocess.check_call([python_exe, "-m", "pip", "install"] + missing)
        _add_user_site_to_path()


def ensure_gradio_client():
    _add_user_site_to_path()
    try:
        from gradio_client import Client, handle_file
        return True
    except ImportError:
        python_exe = sys.executable
        subprocess.check_call([python_exe, "-m", "pip", "install", "gradio_client"])
        _add_user_site_to_path()
        return True


class HardwareMonitorProperties(PropertyGroup):
    cpu_usage: FloatProperty(name="CPU %", default=0.0)
    cpu_temp: FloatProperty(name="CPU Temp", default=0.0)
    ram_used: FloatProperty(name="RAM Used GB", default=0.0)
    ram_total: FloatProperty(name="RAM Total GB", default=0.0)
    gpu_usage: FloatProperty(name="GPU %", default=0.0)
    gpu_temp: FloatProperty(name="GPU Temp", default=0.0)
    gpu_mem_used: FloatProperty(name="VRAM Used GB", default=0.0)
    gpu_mem_total: FloatProperty(name="VRAM Total GB", default=0.0)
    gpu_name: StringProperty(name="GPU Name", default="")
    available: BoolProperty(name="Available", default=False)


class TrellisImageItem(PropertyGroup):
    path: StringProperty(name="Path", subtype='FILE_PATH')
    preview_name: StringProperty(name="Preview", default="")


class TrellisProperties(PropertyGroup):
    server_url: StringProperty(
        name="Server URL",
        default="http://127.0.0.1:7860/",
    )
    image_path: StringProperty(
        name="Image",
        subtype='FILE_PATH',
    )
    seed: IntProperty(
        name="Seed",
        default=0,
        min=0,
        max=2147483647,
    )
    randomize_seed: BoolProperty(
        name="Randomize Seed",
        default=True,
    )
    ss_guidance_strength: FloatProperty(
        name="SS Guidance",
        description="How closely the sparse structure follows the input image. Higher = more faithful to the image, lower = more creative freedom. (Stage 1)",
        default=7.5, min=0.0, max=10.0,
    )
    ss_sampling_steps: IntProperty(
        name="SS Steps",
        description="Number of diffusion steps for sparse structure generation. More steps = higher quality but slower. 12 is a good balance. (Stage 1)",
        default=12, min=1, max=50,
    )
    slat_guidance_strength: FloatProperty(
        name="SLAT Guidance",
        description="How closely the structured latent follows the input image for fine 3D detail. Higher = more faithful. (Stage 2)",
        default=3.0, min=0.0, max=10.0,
    )
    slat_sampling_steps: IntProperty(
        name="SLAT Steps",
        description="Number of diffusion steps for structured latent generation. More steps = finer detail but slower. (Stage 2)",
        default=12, min=1, max=50,
    )
    mesh_simplify: FloatProperty(
        name="Mesh Simplify",
        description="Polygon reduction ratio for the exported mesh. 0.95 keeps 95% of polygons. Lower = lighter file, less detail.",
        default=0.95, min=0.9, max=0.98,
    )
    texture_size: IntProperty(
        name="Texture Size",
        description="Resolution of the baked texture in pixels. 1024 is default. Use 2048 for close-up objects, 512 for lightweight exports.",
        default=1024, min=512, max=2048,
    )
    use_multiimage: BoolProperty(
        name="Multi-image",
        description="Use multiple views of the same object to improve reconstruction accuracy. Add 1-3 extra images from different angles.",
        default=False,
    )
    multiimage_algo: EnumProperty(
        name="Algorithm",
        description="Method used to fuse multiple views during diffusion",
        items=[
            ("multidiffusion", "Multidiffusion", "Blends all views gradually during sampling. More coherent result, recommended."),
            ("stochastic",     "Stochastic",     "Stochastic sampling across views. Faster but less predictable."),
        ],
        default="multidiffusion",
    )
    extra_images: CollectionProperty(type=TrellisImageItem)
    extra_images_index: IntProperty(default=0)
    preview_image_name: StringProperty(
        name="Preview Image Name",
        default="",
    )
    preview_image: PointerProperty(
        name="Preview",
        type=Image,
    )
    status: StringProperty(
        name="Status",
        default="Ready",
    )
    status_detail: StringProperty(
        name="Status Detail",
        default="",
    )
    gen_step: IntProperty(
        name="Generation Step",
        default=0,
        min=0,
        max=5,
    )
    is_generating: BoolProperty(
        name="Generating",
        default=False,
    )
    connection_status: StringProperty(
        name="Connection Status",
        default="unknown",
    )
    config_expanded: BoolProperty(name="Config", default=False)
    settings_expanded: BoolProperty(name="Settings", default=False)


def _push_status(msg, detail="", step=None):
    bpy.app.timers.register(lambda: _set_status(msg, detail, step), first_interval=0.0)


def _run_generation(props_snapshot, glb_output_path, context_scene_name):
    try:
        from gradio_client import Client, handle_file

        url = props_snapshot["server_url"]
        image_path = props_snapshot["image_path"]

        _push_status("Connecting...", "Connecting to Trellis server", step=1)
        client = Client(url)

        _push_status("Starting session", "Initializing pipeline session", step=1)
        client.predict(api_name="/start_session")

        use_multiimage = props_snapshot["use_multiimage"]
        extra_paths = props_snapshot["extra_image_paths"]

        if use_multiimage:
            all_paths = [image_path] + extra_paths
            _push_status("Preprocessing images", f"Preprocessing {len(all_paths)} views...", step=2)
            processed_list = []
            for p in all_paths:
                proc = client.predict(image=handle_file(p), api_name="/preprocess_image_1")
                processed_list.append(proc)
            processed = processed_list[0]
        else:
            _push_status("Preprocessing image", "Removing background, resizing...", step=2)
            processed = client.predict(image=handle_file(image_path), api_name="/preprocess_image_1")

        seed = props_snapshot["seed"]
        if props_snapshot["randomize_seed"]:
            seed = client.predict(randomize_seed=True, seed=0, api_name="/get_seed")

        ss_steps = int(props_snapshot["ss_sampling_steps"])
        slat_steps = int(props_snapshot["slat_sampling_steps"])

        if use_multiimage:
            algo = props_snapshot["multiimage_algo"]
            _push_status("Generating from multi-view", f"{len(processed_list)} views · {algo} · {ss_steps} steps", step=3)
            client.predict(
                image=handle_file(processed),
                multiimages=[{"image": handle_file(p)} for p in processed_list],
                seed=float(seed),
                ss_guidance_strength=props_snapshot["ss_guidance_strength"],
                ss_sampling_steps=ss_steps,
                slat_guidance_strength=props_snapshot["slat_guidance_strength"],
                slat_sampling_steps=slat_steps,
                multiimage_algo=algo,
                api_name="/image_to_3d"
            )
        else:
            _push_status("Generating sparse structure", f"Diffusion sampling — {ss_steps} steps", step=3)
            client.predict(
                image=handle_file(processed),
                multiimages=[],
                seed=float(seed),
                ss_guidance_strength=props_snapshot["ss_guidance_strength"],
                ss_sampling_steps=ss_steps,
                slat_guidance_strength=props_snapshot["slat_guidance_strength"],
                slat_sampling_steps=slat_steps,
                multiimage_algo=props_snapshot["multiimage_algo"],
                api_name="/image_to_3d"
            )

        _push_status("Extracting mesh & texture", f"Baking texture at {int(props_snapshot['texture_size'])}px", step=4)
        result = client.predict(
            mesh_simplify=props_snapshot["mesh_simplify"],
            texture_size=int(props_snapshot["texture_size"]),
            api_name="/extract_glb"
        )

        glb_path = result[1] if isinstance(result, (list, tuple)) else result

        _push_status("Importing into Blender", "Copying and importing GLB...", step=5)
        import shutil
        shutil.copy(glb_path, glb_output_path)

        bpy.app.timers.register(lambda: _import_glb_and_finish(glb_output_path), first_interval=0.0)

    except Exception as e:
        error_msg = str(e)
        bpy.app.timers.register(lambda: _set_status_error(f"Error: {error_msg}"), first_interval=0.0)


def _set_status(msg, detail="", step=None):
    for scene in bpy.data.scenes:
        if hasattr(scene, "trellis_props"):
            p = scene.trellis_props
            p.status = msg
            p.status_detail = detail
            p.is_generating = True
            if step is not None:
                p.gen_step = step
    for screen in bpy.data.screens:
        for area in screen.areas:
            area.tag_redraw()
    return None


def _set_status_error(msg):
    for scene in bpy.data.scenes:
        if hasattr(scene, "trellis_props"):
            p = scene.trellis_props
            p.status = msg
            p.status_detail = ""
            p.is_generating = False
            p.gen_step = 0
    for screen in bpy.data.screens:
        for area in screen.areas:
            area.tag_redraw()
    return None


def _import_glb_and_finish(glb_path):
    try:
        bpy.ops.import_scene.gltf(filepath=glb_path)
        for scene in bpy.data.scenes:
            if hasattr(scene, "trellis_props"):
                p = scene.trellis_props
                p.status = "Done!"
                p.status_detail = f"Imported: {os.path.basename(glb_path)}"
                p.is_generating = False
                p.gen_step = 0
    except Exception as e:
        _set_status_error(f"Import error: {e}")
    for screen in bpy.data.screens:
        for area in screen.areas:
            area.tag_redraw()
    return None


_hw_data = {}


def _collect_hw_data():
    data = {}
    try:
        import psutil
        data["cpu_usage"] = psutil.cpu_percent(interval=None)
        vm = psutil.virtual_memory()
        data["ram_used"] = vm.used / (1024 ** 3)
        data["ram_total"] = vm.total / (1024 ** 3)
        try:
            temps = psutil.sensors_temperatures()
            cpu_temp = 0.0
            for key in ("coretemp", "k10temp", "cpu_thermal", "acpitz"):
                if key in temps and temps[key]:
                    cpu_temp = temps[key][0].current
                    break
            data["cpu_temp"] = cpu_temp
        except Exception:
            data["cpu_temp"] = 0.0
    except Exception:
        pass
    try:
        import pynvml
        pynvml.nvmlInit()
        handle = pynvml.nvmlDeviceGetHandleByIndex(0)
        data["gpu_name"] = pynvml.nvmlDeviceGetName(handle)
        util = pynvml.nvmlDeviceGetUtilizationRates(handle)
        data["gpu_usage"] = float(util.gpu)
        data["gpu_temp"] = float(pynvml.nvmlDeviceGetTemperature(handle, pynvml.NVML_TEMPERATURE_GPU))
        mem = pynvml.nvmlDeviceGetMemoryInfo(handle)
        data["gpu_mem_used"] = mem.used / (1024 ** 3)
        data["gpu_mem_total"] = mem.total / (1024 ** 3)
    except Exception:
        pass
    return data


def _hw_monitor_thread():
    import time
    while True:
        global _hw_data
        _hw_data = _collect_hw_data()
        time.sleep(2.0)


def _apply_hw_data():
    if not _hw_data:
        return 2.0
    for scene in bpy.data.scenes:
        if not hasattr(scene, "hw_monitor"):
            continue
        m = scene.hw_monitor
        m.available = True
        m.cpu_usage = _hw_data.get("cpu_usage", 0.0)
        m.cpu_temp = _hw_data.get("cpu_temp", 0.0)
        m.ram_used = _hw_data.get("ram_used", 0.0)
        m.ram_total = _hw_data.get("ram_total", 0.0)
        m.gpu_usage = _hw_data.get("gpu_usage", 0.0)
        m.gpu_temp = _hw_data.get("gpu_temp", 0.0)
        m.gpu_mem_used = _hw_data.get("gpu_mem_used", 0.0)
        m.gpu_mem_total = _hw_data.get("gpu_mem_total", 0.0)
        m.gpu_name = _hw_data.get("gpu_name", "")
    for screen in bpy.data.screens:
        for area in screen.areas:
            area.tag_redraw()
    return 2.0




def _do_ping(url):
    import urllib.request
    try:
        urllib.request.urlopen(url, timeout=3)
        return "online"
    except Exception:
        return "offline"


def _check_server_status():
    url = None
    for scene in bpy.data.scenes:
        if hasattr(scene, "trellis_props"):
            url = scene.trellis_props.server_url.rstrip("/") + "/"
            break
    if not url:
        return 5.0

    def _ping_thread():
        result = _do_ping(url)
        def _apply():
            for scene in bpy.data.scenes:
                if hasattr(scene, "trellis_props"):
                    scene.trellis_props.connection_status = result
            for screen in bpy.data.screens:
                for area in screen.areas:
                    area.tag_redraw()
            return None
        bpy.app.timers.register(_apply, first_interval=0.0)

    threading.Thread(target=_ping_thread, daemon=True).start()
    return 5.0


_trellis_terminal_pid = None


class TRELLIS_OT_open_terminal(Operator):
    bl_idname = "trellis.open_terminal"
    bl_label = "Start in Terminal"
    bl_description = "Launch Trellis server in an external terminal window"

    def execute(self, context):
        global _trellis_terminal_pid
        prefs = context.preferences.addons[__name__].preferences
        bat_path = bpy.path.abspath(prefs.server_bat_path)
        if not bat_path:
            self.report({'ERROR'}, "Set the Trellis start script in Configuration first")
            return {'CANCELLED'}
        if not os.path.isfile(bat_path):
            self.report({'ERROR'}, f"File not found: {bat_path}")
            return {'CANCELLED'}
        try:
            proc = subprocess.Popen(
                ["cmd.exe", "/K", bat_path],
                cwd=os.path.dirname(bat_path),
                creationflags=subprocess.CREATE_NEW_CONSOLE,
            )
            _trellis_terminal_pid = proc.pid
        except Exception as e:
            self.report({'ERROR'}, f"Failed to open terminal: {e}")
            return {'CANCELLED'}
        return {'FINISHED'}



class TRELLIS_OT_pick_image(Operator):
    bl_idname = "trellis.pick_image"
    bl_label = "Load Image"
    bl_description = "Select an image file"

    filepath: StringProperty(subtype='FILE_PATH')
    filter_image: BoolProperty(default=True, options={'HIDDEN'})
    filter_glob: StringProperty(default="*.png;*.jpg;*.jpeg;*.bmp;*.tga;*.webp", options={'HIDDEN'})

    def execute(self, context):
        props = context.scene.trellis_props
        props.image_path = self.filepath

        abs_path = bpy.path.abspath(self.filepath)
        img_name = "__trellis_preview__"

        existing = bpy.data.images.get(img_name)
        if existing:
            bpy.data.images.remove(existing)

        try:
            img = bpy.data.images.load(abs_path)
            img.name = img_name
            props.preview_image_name = img_name
            props.preview_image = img
        except Exception:
            props.preview_image_name = ""
            props.preview_image = None

        return {'FINISHED'}

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}


class TRELLIS_OT_clear_image(Operator):
    bl_idname = "trellis.clear_image"
    bl_label = "Clear Image"
    bl_description = "Remove the selected image"

    def execute(self, context):
        props = context.scene.trellis_props
        props.image_path = ""
        existing = bpy.data.images.get(props.preview_image_name)
        if existing:
            bpy.data.images.remove(existing)
        props.preview_image_name = ""
        props.preview_image = None
        return {'FINISHED'}


class TRELLIS_OT_add_extra_image(Operator):
    bl_idname = "trellis.add_extra_image"
    bl_label = "Add View"
    bl_description = "Add an extra image view for multi-image mode"

    filepath: StringProperty(subtype='FILE_PATH')
    filter_image: BoolProperty(default=True, options={'HIDDEN'})
    filter_glob: StringProperty(default="*.png;*.jpg;*.jpeg;*.bmp;*.tga;*.webp", options={'HIDDEN'})

    def execute(self, context):
        props = context.scene.trellis_props
        abs_path = bpy.path.abspath(self.filepath)
        item = props.extra_images.add()
        item.path = self.filepath
        idx = len(props.extra_images) - 1
        img_name = f"__trellis_extra_{idx}__"
        existing = bpy.data.images.get(img_name)
        if existing:
            bpy.data.images.remove(existing)
        try:
            img = bpy.data.images.load(abs_path)
            img.name = img_name
            item.preview_name = img_name
        except Exception:
            item.preview_name = ""
        return {'FINISHED'}

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}


class TRELLIS_OT_remove_extra_image(Operator):
    bl_idname = "trellis.remove_extra_image"
    bl_label = "Remove"
    bl_description = "Remove this extra image"

    index: IntProperty()

    def execute(self, context):
        props = context.scene.trellis_props
        if 0 <= self.index < len(props.extra_images):
            item = props.extra_images[self.index]
            img = bpy.data.images.get(item.preview_name)
            if img:
                bpy.data.images.remove(img)
            props.extra_images.remove(self.index)
        return {'FINISHED'}


class TRELLIS_OT_generate(Operator):
    bl_idname = "trellis.generate"
    bl_label = "Generate 3D"
    bl_description = "Send image to Trellis and import resulting GLB"

    def execute(self, context):
        props = context.scene.trellis_props

        if not props.image_path:
            self.report({'ERROR'}, "Select an image first")
            return {'CANCELLED'}

        image_path = bpy.path.abspath(props.image_path)
        if not os.path.isfile(image_path):
            self.report({'ERROR'}, f"File not found: {image_path}")
            return {'CANCELLED'}

        try:
            ensure_gradio_client()
        except Exception as e:
            self.report({'ERROR'}, f"Cannot install gradio_client: {e}")
            return {'CANCELLED'}

        output_dir = tempfile.gettempdir()
        glb_output = os.path.join(output_dir, "trellis_output.glb")

        extra_paths = [bpy.path.abspath(item.path) for item in props.extra_images if item.path]
        use_multiimage = props.use_multiimage and len(extra_paths) > 0

        props_snapshot = {
            "server_url": props.server_url,
            "image_path": image_path,
            "seed": props.seed,
            "randomize_seed": props.randomize_seed,
            "ss_guidance_strength": props.ss_guidance_strength,
            "ss_sampling_steps": props.ss_sampling_steps,
            "slat_guidance_strength": props.slat_guidance_strength,
            "slat_sampling_steps": props.slat_sampling_steps,
            "mesh_simplify": props.mesh_simplify,
            "texture_size": props.texture_size,
            "multiimage_algo": props.multiimage_algo,
            "use_multiimage": use_multiimage,
            "extra_image_paths": extra_paths,
        }

        props.status = "Connecting to Trellis..."
        props.is_generating = True

        t = threading.Thread(
            target=_run_generation,
            args=(props_snapshot, glb_output, context.scene.name),
            daemon=True
        )
        t.start()

        return {'FINISHED'}


class TRELLIS_PT_panel(Panel):
    bl_label = "Trellis 3D Generator"
    bl_idname = "TRELLIS_PT_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Trellis'

    def draw(self, context):
        layout = self.layout
        props = context.scene.trellis_props
        m = context.scene.hw_monitor
        # ── Config ──────────────────────────────────────────────
        box = layout.box()
        row = box.row()
        row.prop(props, "config_expanded",
                 icon='TRIA_DOWN' if props.config_expanded else 'TRIA_RIGHT',
                 emboss=False, text="Configuration")
        if props.connection_status == "online":
            row.label(text="Online", icon='CHECKMARK')
        else:
            row.label(text="Offline", icon='X')

        if props.config_expanded:
            prefs = context.preferences.addons[__name__].preferences
            box.prop(prefs, "server_bat_path", text="Script")
            box.prop(props, "server_url", text="URL")
            start_row = box.row()
            start_row.enabled = props.connection_status != "online"
            start_row.operator("trellis.open_terminal", text="Start in Terminal", icon='PLAY')

        layout.separator(factor=0.5)

        # ── Image ────────────────────────────────────────────────
        box = layout.box()
        if props.image_path:
            img = bpy.data.images.get(props.preview_image_name)
            if img:
                img.preview_ensure()
                if img.preview and img.preview.icon_id:
                    box.template_icon(icon_value=img.preview.icon_id, scale=7.0)
            row = box.row(align=True)
            row.label(text=os.path.basename(props.image_path), icon='IMAGE_DATA')
            row.operator("trellis.pick_image", text="", icon='FILEBROWSER')
            row.operator("trellis.clear_image", text="", icon='X')
        else:
            box.operator("trellis.pick_image", text="Load Image", icon='FILEBROWSER')

        # multi-image toggle + views
        row = box.row()
        row.prop(props, "use_multiimage", text="Multi-image")
        if props.use_multiimage:
            for i, item in enumerate(props.extra_images):
                row = box.row(align=True)
                img = bpy.data.images.get(item.preview_name)
                if img:
                    img.preview_ensure()
                    if img.preview and img.preview.icon_id:
                        row.template_icon(icon_value=img.preview.icon_id, scale=2.5)
                row.label(text=os.path.basename(item.path) if item.path else "—", icon='IMAGE_DATA')
                op = row.operator("trellis.remove_extra_image", text="", icon='X')
                op.index = i
            add_row = box.row()
            add_row.enabled = len(props.extra_images) < 3
            add_row.operator("trellis.add_extra_image",
                             text=f"Add View ({len(props.extra_images)}/3)", icon='ADD')

        layout.separator(factor=0.5)

        # ── Settings ─────────────────────────────────────────────
        box = layout.box()

        # basics — always visible
        row = box.row(align=True)
        row.prop(props, "randomize_seed", text="Random Seed")
        if not props.randomize_seed:
            row.prop(props, "seed", text="")
        col = box.column(align=True)
        col.prop(props, "ss_sampling_steps")
        col.prop(props, "slat_sampling_steps")
        col.prop(props, "texture_size")

        # advanced — collapsible
        row = box.row()
        row.prop(props, "settings_expanded",
                 icon='TRIA_DOWN' if props.settings_expanded else 'TRIA_RIGHT',
                 emboss=False, text="Advanced")

        if props.settings_expanded:
            col = box.column(align=True)
            col.prop(props, "ss_guidance_strength")
            col.prop(props, "slat_guidance_strength")
            if props.use_multiimage:
                box.prop(props, "multiimage_algo")
            box.separator(factor=0.3)
            box.label(text="GLB Export", icon='EXPORT')
            col = box.column(align=True)
            col.prop(props, "mesh_simplify")

        layout.separator(factor=0.5)

        # ── Generate button ──────────────────────────────────────
        row = layout.row()
        row.scale_y = 1.8
        row.enabled = not props.is_generating and bool(props.image_path)
        row.operator("trellis.generate", icon='MESH_ICOSPHERE')

        # ── Progress + HW monitor (only while generating) ────────
        if props.is_generating:
            layout.separator(factor=0.5)
            box = layout.box()

            # step list
            steps = ["Connect", "Preprocess", "Diffusion", "Mesh & Texture", "Import"]
            col = box.column(align=True)
            for idx, label in enumerate(steps, start=1):
                row = col.row(align=True)
                if props.gen_step > idx:
                    row.label(text=label, icon='CHECKMARK')
                elif props.gen_step == idx:
                    row.label(text=f"{label}  —  {props.status_detail}" if props.status_detail else label, icon='TIME')
                else:
                    row.label(text=label, icon='BLANK1')

            # HW monitor — retro table
            if m.available:
                box.separator(factor=0.4)
                hw = box.box()
                hw.scale_y = 0.75

                def bar(pct, width=10):
                    filled = int(pct / 100 * width)
                    return "[" + "#" * filled + "-" * (width - filled) + "]"

                ram_pct  = (m.ram_used  / m.ram_total  * 100) if m.ram_total  else 0
                vram_pct = (m.gpu_mem_used / m.gpu_mem_total * 100) if m.gpu_mem_total else 0
                cpu_t    = f" {m.cpu_temp:.0f}C" if m.cpu_temp > 0 else ""
                gpu_t    = f" {m.gpu_temp:.0f}C" if m.gpu_temp > 0 else ""

                hw.label(text=" --- SYSTEM MONITOR ---")
                r = hw.row()
                r.alert = m.cpu_usage > 85
                r.label(text=f" CPU  {bar(m.cpu_usage)}  {m.cpu_usage:3.0f}%{cpu_t}")
                r = hw.row()
                r.alert = ram_pct > 85
                r.label(text=f" RAM  {bar(ram_pct)}  {m.ram_used:.1f}/{m.ram_total:.0f}GB")
                if m.gpu_mem_total > 0:
                    r = hw.row()
                    r.alert = m.gpu_usage > 85
                    r.label(text=f" GPU  {bar(m.gpu_usage)}  {m.gpu_usage:3.0f}%{gpu_t}")
                    r = hw.row()
                    r.alert = vram_pct > 85
                    r.label(text=f" VRAM {bar(vram_pct)}  {m.gpu_mem_used:.1f}/{m.gpu_mem_total:.0f}GB")

        elif props.status == "Done!":
            row = layout.row()
            row.label(text=props.status_detail or "Done!", icon='CHECKMARK')


classes = (
    TrellisAddonPreferences,
    HardwareMonitorProperties,
    TrellisImageItem,
    TrellisProperties,
    TRELLIS_OT_open_terminal,
    TRELLIS_OT_pick_image,
    TRELLIS_OT_clear_image,
    TRELLIS_OT_add_extra_image,
    TRELLIS_OT_remove_extra_image,
    TRELLIS_OT_generate,
    TRELLIS_PT_panel,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.trellis_props = bpy.props.PointerProperty(type=TrellisProperties)
    bpy.types.Scene.hw_monitor = bpy.props.PointerProperty(type=HardwareMonitorProperties)
    if not bpy.app.timers.is_registered(_check_server_status):
        bpy.app.timers.register(_check_server_status, first_interval=2.0, persistent=True)
    if not bpy.app.timers.is_registered(_apply_hw_data):
        bpy.app.timers.register(_apply_hw_data, first_interval=1.0, persistent=True)
    try:
        ensure_hw_libs()
        t = threading.Thread(target=_hw_monitor_thread, daemon=True)
        t.start()
    except Exception:
        pass


def unregister():
    global _trellis_terminal_pid
    if _trellis_terminal_pid is not None:
        try:
            subprocess.call(
                ["taskkill", "/F", "/T", "/PID", str(_trellis_terminal_pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception:
            pass
        _trellis_terminal_pid = None
    if bpy.app.timers.is_registered(_check_server_status):
        bpy.app.timers.unregister(_check_server_status)
    if bpy.app.timers.is_registered(_apply_hw_data):
        bpy.app.timers.unregister(_apply_hw_data)
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    del bpy.types.Scene.trellis_props
    del bpy.types.Scene.hw_monitor


if __name__ == "__main__":
    register()
