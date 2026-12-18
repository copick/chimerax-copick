# Python
import json
from copy import deepcopy
from sys import platform
from typing import Any, Dict, List, Optional, Tuple

# Copick
import copick
import numpy as np
from chimerax.artiax.ArtiaX import OPTIONS_PARTLIST_CHANGED
from chimerax.artiax.io.formats import get_formats

# ArtiaX
from chimerax.artiax.particle.ParticleList import (
    ParticleList,
    lock_particlelist,
)
from chimerax.core.commands import log_equivalent_command, run
from chimerax.core.models import MODEL_DISPLAY_CHANGED, REMOVE_MODELS, Surface

# ChimeraX
from chimerax.core.tools import ToolInstance

# OME-Zarr
from chimerax.ome_zarr.open import open_ome_zarr_from_store
from chimerax.ui import MainToolWindow
from copick.impl.filesystem import CopickTomogramFSSpec
from copick.models import CopickMesh, CopickPicks, CopickSegmentation
from copick.util.uri import serialize_copick_uri
from copick_shared_ui.core.thumbnail_cache import set_global_cache_config, set_global_cache_image_interface
from copick_shared_ui.core.types import copick_object_type, segmentation_type_flags, segmentation_type_of
from copick_shared_ui.util.instances import instance_colors

# Qt
from Qt.QtCore import QModelIndex
from Qt.QtGui import QFont
from Qt.QtWidgets import QVBoxLayout

from .filaments.controller import FilamentController
from .misc.colorops import palette_from_root
from .misc.meshops import ensure_mesh
from .misc.pickops import (
    append_no_duplicates,
    is_filament,
    point_from_pose,
    point_identity,
    point_pose,
    with_new_particle_defaults,
)
from .misc.settings import CoPickSettings
from .misc.spotlight import SpotlightManager
from .misc.tomostate import apply_view_state, capture_view_state
from .misc.volops import set_step
from .segmentation.controller import SegmentationController

# from .ui.pickstable import TablePicks
from .ui.EntityTable import TablePicks

# This tool
from .ui.main_widget import MainWidget
from .ui.tree import TreeTomogram


def build_command(command: str, *args: Any, **kwargs: Any) -> str:
    """Build a ChimeraX command string from positional args and keyword options.

    ``None``-valued positionals/keywords are skipped. Any token containing whitespace is
    single-quoted (copick names forbid whitespace, so this is just a safety net). Used to
    echo the command equivalent to a UI action into the log.
    """

    def quote(value: Any) -> str:
        text = str(value)
        return f"'{text}'" if any(c.isspace() for c in text) else text

    parts = [command]
    parts.extend(quote(a) for a in args if a is not None)
    for key, value in kwargs.items():
        if value is None:
            continue
        parts.append(f"{key} {quote(value)}")
    return " ".join(parts)


TomoKey = Tuple[str, float, str]
"""(run name, voxel size, tomo type) identifying a loaded tomogram."""


def _tomo_key(tomo) -> TomoKey:
    return (tomo.voxel_spacing.run.name, float(tomo.voxel_spacing.voxel_size), tomo.tomo_type)


class CopickTool(ToolInstance):
    # Does this instance persist when session closes
    SESSION_ENDURING = False
    # We do save/restore in sessions
    SESSION_SAVE = False
    # User guide page for this tool
    help = "help:user/tools/copick.html"

    # Let ChimeraX know about our help page
    def __init__(self, session, tool_name):
        # Suppress SSH client logging to reduce console noise
        import logging

        logging.getLogger("asyncssh").setLevel(logging.WARNING)
        logging.getLogger("asyncssh.sftp").setLevel(logging.WARNING)

        # Initialize base class
        super().__init__(session, tool_name)

        # Display Name
        self.display_name = "copick"

        # Store self in session
        session.copick = self

        # Vars for tracking objects
        self.active_volume = None
        """The shown tomogram (exactly one of the loaded tomograms is displayed)."""
        self._loaded_tomos: Dict[TomoKey, Any] = {}
        """Loaded tomograms of the current run, in load order (used for cycling)."""
        self._tomo_mru: List[TomoKey] = []
        """Loaded tomogram keys, least recently shown first (flip-back and eviction)."""
        self._tomo_switching = False
        self._tomo_closing = False

        # Set the font
        if platform == "darwin":
            self.font = QFont("Arial", 10)
        else:
            self.font = QFont("Arial", 7)

        self.settings = CoPickSettings(session, "copick", version="1")
        """Settings."""

        # Filaments (tracing) and instance/panoptic segmentations (surfaces, instance editing); the UI binds to them.
        self.filaments = FilamentController(self)
        self.segmentations = SegmentationController(self)

        # UI
        self.tool_window = MainToolWindow(self, close_destroys=False)
        self._build_ui()

        # Attribute the bundled OpenMoji emoji font (CC BY-SA 4.0) in the log.
        # No-op unless the font was actually loaded (Linux).
        from .ui.emoji_font import log_emoji_attribution

        log_emoji_attribution(session)

        self.root = None
        self.picks_map = {}
        """Map picks to particle lists."""
        self.seg_map = {}
        """Map segmentations to volumes."""
        self.mesh_map = {}
        """Map meshes to surface objects."""
        self.instance_masks = {}
        """Per particle list, the particles shown by the instance browser (hide/isolate by instance ID)."""

        # Mouse Modes
        from .mouse.mousemodes import COPICK_EDIT_MODES, WheelMovePlanesMode

        self.wheel_move_planes_mode = WheelMovePlanesMode(self.session)
        self.session.ui.mouse_modes.add_mode(self.wheel_move_planes_mode)
        run(self.session, "ui mousemode shift wheel 'move copick planes'")
        for mode_class in COPICK_EDIT_MODES:
            self.session.ui.mouse_modes.add_mode(mode_class(self.session))

        # Keep trigger handler refs so they can be removed in delete(); otherwise the
        # session-level handlers keep firing into a deleted tool after close session.
        self._trigger_handlers = [
            self.session.triggers.add_handler("app quit", self._store),
            self.session.triggers.add_handler("set mouse mode", self._update_mouse_info_label),
            self.session.triggers.add_handler("set mouse mode", self._on_mouse_mode_set),
            self.session.triggers.add_handler("selection changed", self._on_selection_changed),
            # Fired by models themselves (``select``, Ctrl-click, ``select clear``); the general "selection changed"
            # trigger above only fires while atomic structures (ArtiaX particle lists) exist.
            self.session.triggers.add_handler("model selection changed", self._on_model_selection_changed),
            self.session.triggers.add_handler(MODEL_DISPLAY_CHANGED, self._on_model_display_changed),
            self.session.triggers.add_handler(REMOVE_MODELS, self._on_models_removed),
        ]
        self._artiax_trigger_handlers = [
            self.session.ArtiaX.triggers.add_handler(OPTIONS_PARTLIST_CHANGED, self._update_object_info_label),
        ]

        # Info label
        self._show_info_label = True
        self._update_mouse_info_label()
        self._update_object_info_label()

        # Shortcuts
        from .shortcuts.shortcuts import register_shortcuts

        register_shortcuts(self.session)
        run(session, "cks")

        # Stepper (see "Particle stepper" below)
        self._stepper_pl = None
        self._stepper_count = 0
        self._active_particle = None

        # Spotlight mode
        self.spotlight = SpotlightManager(self)

        # The stepper follows ArtiaX's current particle list and tracks particles being
        # picked/removed (markers are atoms, so atomic "changes" covers both).
        from chimerax.atomic import get_triggers as get_atomic_triggers

        self._artiax_trigger_handlers.append(
            self.session.ArtiaX.triggers.add_handler(OPTIONS_PARTLIST_CHANGED, self._on_options_partlist_changed),
        )
        self._atomic_changes_handler = get_atomic_triggers().add_handler("changes", self._on_atomic_changes)
        self._refresh_stepper()

        # Colors
        self.palette_command = ""

        # Config file location
        self.config_file = None

    def _build_ui(self):
        tw = self.tool_window

        self._layout = QVBoxLayout()
        self._mw = MainWidget(self)
        self._layout.addWidget(self._mw)

        # Position the tool window first
        tw.manage("left")

        # Set the main widget layout
        tw.ui_area.setLayout(self._layout)

        # Now create gallery widget after tool window is positioned and sized properly
        self._mw._build_gallery_widget_deferred()

    def from_config_file(self, config_file: str):
        if self.root is not None:
            self.store()
            self.close_all()
            self.close_all_tomograms()
            self._mw.clear_all_tables()

        self.config_file = config_file
        self.root = copick.from_file(config_file)

        # Initialize thumbnail cache with config file
        set_global_cache_config(config_file, app_name="copick")

        # Set up image interface for thumbnail cache
        from copick_shared_ui.core.image_interface import get_image_interface

        image_interface = get_image_interface()
        if image_interface:
            set_global_cache_image_interface(image_interface, app_name="copick")

        self._mw.set_root(self.root)
        self.palette_command = palette_from_root(self.root)

        # The previous copick session (root + runs + objects) is a self-contained reference
        # cycle once the UI models and tomograms referencing it have been torn down above.
        # Clear the undo history (which pins deleted models via view snapshots) and collect so
        # a reloaded project does not keep the old, dead session in memory.
        import gc

        self._clear_undo_history()
        gc.collect()

    def close_all(self):
        for _p, pl in self.picks_map.items():
            pl.delete()
        self.picks_map = {}
        self._stepper_pl = None
        self._active_particle = None
        self._refresh_stepper()

        for _s, vol in self.seg_map.items():
            vol.delete()
        self.seg_map = {}

        for _m, surf in self.mesh_map.items():
            surf.delete()
        self.mesh_map = {}

        self.instance_masks = {}
        self.filaments.close_all()
        self.segmentations.close_all()

    def _store(self, *args, **kwargs):
        self.store()

    def store(self):
        for pick, pl in self.picks_map.items():
            if pick.from_tool or pick.read_only:
                continue

            # The shift is the transform's translation: copick's centre is location + t, ArtiaX's origin + shift.
            points = [
                point_from_pose(
                    origin=p.origin_coord,
                    shift=p.translation.translation(),
                    rotation=p.rotation.matrix,
                    instance_id=p["instance_id"],
                    score=p["score"],
                )
                for _id, p in pl.data
            ]

            pick.points = points
            pick.store()

        # Edited filament sets opened from an editable file are stored too.
        self.filaments.save_dirty()

    def close_all_tomograms(self):
        """Close every loaded tomogram (run switch, project reload)."""
        # Spotlight is bound to the active volume; disable before deleting it.
        if getattr(self, "spotlight", None) and self.spotlight.enabled:
            self.spotlight.disable(restore_volume=False)
            self.session.logger.info("[spotlight] disabled (tomogram closed)")

        self._tomo_closing = True
        try:
            vols = list(self._loaded_tomos.values())
            if self.active_volume is not None and self.active_volume not in vols:
                vols.append(self.active_volume)
            for vol in vols:
                if not vol.deleted:
                    vol.delete()
        finally:
            self._tomo_closing = False

        self._loaded_tomos.clear()
        self._tomo_mru.clear()
        self.active_volume = None
        self._collect_freed_tomograms()
        self._refresh_tomogram_markers()

    def _collect_freed_tomograms(self):
        # Clear the undo history so just-deleted Tomograms are not pinned in memory by the
        # view command's NamedView snapshots (see _clear_undo_history). Then force a collection
        # so the Tomogram (whose own trigger handler forms a reference cycle) is reclaimed
        # promptly instead of lingering with its (large) volume data until the next cyclic GC.
        import gc

        self._clear_undo_history()
        gc.collect()

    def _clear_undo_history(self):
        """Clear ChimeraX's undo/redo stacks.

        The ``view`` command records UndoView actions whose NamedView snapshots hold every
        model (tomograms included) as dict keys. Because copick deletes tomograms directly
        when switching/reloading, those heavy deleted volumes stay pinned in the bounded
        undo stack until they age out, causing memory pressure and sluggish slicing. Neither
        copick nor ArtiaX uses the undo system, so clearing it here is safe and releases them.
        """
        undo = getattr(self.session, "undo", None)
        if undo is None:
            return
        try:
            undo.undo_stack.clear()
            undo.redo_stack.clear()
        except AttributeError:
            pass

    def load_tomo(self, tomo: CopickTomogramFSSpec, zarr_level: int = None):
        """Load a tomogram from the copick backend system and register it (hidden unless first).

        Parameters
        ----------
        tomo:
            The copick tomogram to load.
        zarr_level:
            Resolution pyramid level to display initially (0=full, 1=2x, 2=4x). When
            ``None`` the persistent ``settings.zarr_level`` preference is used.
        """
        name = f"{tomo.voxel_spacing.run.name} - {tomo.voxel_spacing.voxel_size} - {tomo.tomo_type}"

        # Get preferred zarr level from persistent settings and convert to initial step.
        # Loading with scales=None preserves all resolution levels in a WrappedZarrGrid,
        # which allows ChimeraX's step UI to switch between them dynamically.
        if zarr_level is None:
            zarr_level = self.settings.zarr_level
        step = 2**zarr_level
        initial_step = (step, step, step)

        mods, msg = open_ome_zarr_from_store(
            self.session, tomo.zarr(), name, initial_step=initial_step
        )

        vol = mods[0].child_models()[0]
        self.session.models.add([vol])

        # ArtiaX creates a new volume object, so we need to use that one instead of the zarr model.
        # Only the first tomogram of a run gets ArtiaX's full import (XY view, clip off); later
        # ones are added quietly so the user's camera and clipping survive the switch.
        if self._live_tomo_keys():
            tomo_vol = self._import_tomogram_quiet(vol)
        else:
            tomo_vol = self.session.ArtiaX.import_tomogram(vol)
        tomo_vol.copick_tomo = tomo

        self._loaded_tomos[_tomo_key(tomo)] = tomo_vol
        return tomo_vol

    def _import_tomogram_quiet(self, vol):
        """ArtiaX ``import_tomogram`` without its camera reset (``artiax view xy``) and ``clip off``."""
        from chimerax.artiax.ArtiaX import TOMOGRAM_ADD
        from chimerax.artiax.volume.Tomogram import Tomogram

        artia = self.session.ArtiaX
        tomo_vol = Tomogram.from_volume(self.session, vol)
        tomo_vol.display = False
        artia.tomograms.add([tomo_vol])
        artia.triggers.activate_trigger(TOMOGRAM_ADD, tomo_vol)
        run(self.session, f"volume #{tomo_vol.id_string} capFaces false", log=False)
        tomo_vol.normal = (0, 0, 1)
        tomo_vol.integer_slab_position = tomo_vol.slab_count // 2 + 1
        return tomo_vol

    # ---------------------------------------------------------------------------------------
    # Loaded tomograms: several per run stay loaded, exactly one (``active_volume``) is shown.
    # ---------------------------------------------------------------------------------------
    def _live_tomo_keys(self) -> List[TomoKey]:
        return [k for k, v in self._loaded_tomos.items() if not v.deleted]

    def _key_for_volume(self, vol) -> Optional[TomoKey]:
        for k, v in self._loaded_tomos.items():
            if v is vol:
                return k
        return None

    def tomogram_state(self, tomo) -> Optional[str]:
        """``"shown"``, ``"loaded"`` or ``None`` for a copick tomogram (used by the tree markers)."""
        vol = self._loaded_tomos.get(_tomo_key(tomo))
        if vol is None or vol.deleted:
            return None
        return "shown" if vol is self.active_volume else "loaded"

    @property
    def loaded_tomograms(self) -> List[Tuple[TomoKey, Any]]:
        """Live loaded tomograms in load order."""
        return [(k, v) for k, v in self._loaded_tomos.items() if not v.deleted]

    def show_tomogram(self, key: TomoKey):
        """Show a loaded tomogram, hiding the others and carrying over the current view state."""
        target = self._loaded_tomos.get(key)
        if target is None or target.deleted:
            return

        prev = self.active_volume
        if prev is not None and prev.deleted:
            prev = None

        if prev is target:
            self._touch_mru(key)
            self._refresh_tomogram_markers()
            self._mw.reveal_tomogram(target.copick_tomo)
            return

        spotlight_on = bool(getattr(self, "spotlight", None) and self.spotlight.enabled)
        if spotlight_on:
            self.spotlight.disable(restore_volume=False)

        state = capture_view_state(prev) if prev is not None else None

        self._tomo_switching = True
        try:
            if state is not None:
                prev._is_clipped = False
                apply_view_state(target, state)
            for vol in self._loaded_tomos.values():
                if not vol.deleted:
                    vol.display = vol is target
        finally:
            self._tomo_switching = False

        self.active_volume = target
        artia = self.session.ArtiaX
        artia.selected_tomogram = target.id
        artia.options_tomogram = target.id
        self._touch_mru(key)

        if spotlight_on:
            self.spotlight.enable()

        self._enforce_tomo_cap()
        self._refresh_tomogram_markers()
        self._mw.reveal_tomogram(target.copick_tomo)

    def _touch_mru(self, key: TomoKey):
        if key in self._tomo_mru:
            self._tomo_mru.remove(key)
        self._tomo_mru.append(key)

    def show_next_tomogram(self):
        """Show the next loaded tomogram in load order (wraps around)."""
        keys = self._live_tomo_keys()
        if len(keys) < 2:
            self.session.logger.status("Only one tomogram loaded.")
            return
        cur = self._key_for_volume(self.active_volume)
        idx = keys.index(cur) if cur in keys else -1
        self.show_tomogram(keys[(idx + 1) % len(keys)])

    def show_previous_tomogram(self):
        """Flip back to the previously shown tomogram."""
        live = set(self._live_tomo_keys())
        cur = self._key_for_volume(self.active_volume)
        for key in reversed(self._tomo_mru):
            if key != cur and key in live:
                self.show_tomogram(key)
                return
        self.session.logger.status("No other tomogram loaded.")

    def unload_tomogram(self, key: TomoKey, collect: bool = True):
        """Close one loaded tomogram; if it is shown, the previously shown one takes its place."""
        vol = self._loaded_tomos.get(key)
        if vol is None:
            return

        if vol is self.active_volume and not vol.deleted:
            live = set(self._live_tomo_keys())
            others = [k for k in reversed(self._tomo_mru) if k != key and k in live]
            if others:
                self.show_tomogram(others[0])
            elif getattr(self, "spotlight", None) and self.spotlight.enabled:
                self.spotlight.disable(restore_volume=False)

        self._loaded_tomos.pop(key, None)
        if key in self._tomo_mru:
            self._tomo_mru.remove(key)

        self._tomo_closing = True
        try:
            if not vol.deleted:
                vol.delete()
        finally:
            self._tomo_closing = False

        if self.active_volume is vol:
            self.active_volume = None

        if collect:
            self._collect_freed_tomograms()
            self._refresh_tomogram_markers()

    def unload_other_tomograms(self):
        """Close all loaded tomograms except the shown one."""
        cur = self._key_for_volume(self.active_volume)
        for key in [k for k in self._loaded_tomos if k != cur]:
            self.unload_tomogram(key, collect=False)
        self._collect_freed_tomograms()
        self._refresh_tomogram_markers()

    def _enforce_tomo_cap(self):
        """Unload least recently shown tomograms beyond ``settings.max_loaded_tomograms``."""
        cap = max(1, int(self.settings.max_loaded_tomograms))
        evicted = False
        while len(self._live_tomo_keys()) > cap:
            live = set(self._live_tomo_keys())
            cur = self._key_for_volume(self.active_volume)
            order = [k for k in self._tomo_mru if k in live] + [k for k in live if k not in self._tomo_mru]
            victims = [k for k in order if k != cur]
            if not victims:
                break
            self.unload_tomogram(victims[0], collect=False)
            evicted = True
        if evicted:
            self._collect_freed_tomograms()
            self._refresh_tomogram_markers()

    def _refresh_tomogram_markers(self):
        mw = getattr(self, "_mw", None)
        if mw is not None:
            mw.refresh_tomogram_markers()

    def _on_model_display_changed(self, _trigger_name, model):
        # Two coplanar tomogram slabs cannot be shown together (they z-fight, or ChimeraX blends
        # same-grid images to black), so showing a hidden loaded tomogram by any other route
        # (Model Panel, ``show`` command, ArtiaX panel) switches to it.
        if self._tomo_switching or self._tomo_closing or not model.display:
            return
        if model is self.active_volume:
            return
        key = self._key_for_volume(model)
        if key is None:
            return
        self.show_tomogram(key)

    def _on_models_removed(self, _trigger_name, models):
        # A filament set closed outside copick: the dock stepper and the Annotate window follow.
        filaments = getattr(self, "filaments", None)
        if filaments is not None and any(getattr(m, "edit_session", None) is not None for m in models):
            self.session.ui.thread_safe(filaments.notify)
        # Tomograms closed outside copick (e.g. ``close #1.1.2``) leave the registry.
        if self._tomo_closing:
            return
        removed = [k for k, v in self._loaded_tomos.items() if v in models]
        if not removed:
            return
        was_shown = any(self._loaded_tomos[k] is self.active_volume for k in removed)
        for key in removed:
            self._loaded_tomos.pop(key, None)
            if key in self._tomo_mru:
                self._tomo_mru.remove(key)
        if was_shown:
            live = set(self._live_tomo_keys())
            others = [k for k in reversed(self._tomo_mru) if k in live]
            if others:
                # Defer: don't change displays from inside the model-removal trigger.
                self.session.ui.thread_safe(self.show_tomogram, others[0])
        self._refresh_tomogram_markers()

    def switch_volume(self, index: QModelIndex):
        # Only on valid indices
        if not index.isValid():
            return

        # Only on tomograms
        item = index.internalPointer()
        if not isinstance(item, TreeTomogram):
            return

        tomo = item.tomogram

        # Only if not already shown
        if self.tomogram_state(tomo) == "shown":
            return

        # Log the equivalent command (ChimeraX "log equivalent command" behavior) so the
        # user can see/copy the scriptable form, then perform the action directly.
        log_equivalent_command(
            self.session,
            build_command(
                "copick open run",
                tomo.voxel_spacing.run.name,
                tomo_type=tomo.tomo_type,
                voxel_size=tomo.voxel_spacing.voxel_size,
            ),
        )
        self.open_tomogram(tomo)

    def open_tomogram(self, tomo: CopickTomogramFSSpec, zarr_level: int = None):
        """Open (or switch to) a tomogram, switching the active run/tables as needed.

        Shared by the tree double-click (``switch_volume``), the gallery, the info widget and the
        ``copick open run`` command. Tomograms of the current run stay loaded, so switching back
        to one is instant and keeps the view. When switching to a different run, all tomograms
        are closed, pending edits stored and the previous run's objects closed.
        """
        # Determine whether we are switching to a different run.
        if self.active_volume is not None:
            prev_run_name = self.active_volume.copick_tomo.voxel_spacing.run.name
            new_run = tomo.voxel_spacing.run.name != prev_run_name
        else:
            new_run = True

        if new_run:
            self.close_all_tomograms()
            self.store()
            self.close_all()
            self._mw.set_tables_run(tomo.voxel_spacing.run)

        key = _tomo_key(tomo)
        vol = self._loaded_tomos.get(key)
        if vol is not None and vol.deleted:
            self._loaded_tomos.pop(key)
            vol = None

        if vol is None:
            self.load_tomo(tomo, zarr_level=zarr_level)
            self.show_tomogram(key)
        else:
            self.show_tomogram(key)
            if zarr_level is not None:
                step = 2**zarr_level
                set_step((step, step, step), self.session, vol=vol)

        # Ensure the 3D canvas is showing (not the gallery/details view).
        self._mw._navigate_to_3d()

    def show_particles(self, index: QModelIndex):
        # Only on valid indices
        if not index.isValid():
            return

        # Get entity from unified table model
        model = index.model()
        entity = model.get_entity(index)

        if not isinstance(entity, CopickPicks):
            return

        # Store all the picks
        self.store()

        # Log the equivalent command, then toggle visibility directly.
        will_show = not self.picks_map[entity].display if entity in self.picks_map else True
        verb = "copick open picks" if will_show else "copick hide picks"
        log_equivalent_command(self.session, build_command(verb, serialize_copick_uri(entity)))
        (self._show_picks_entity if will_show else self._hide_picks_entity)(entity)

    def _show_picks_entity(self, picks: CopickPicks):
        """Load (if needed) and show a picks entity. Shared by UI + ``copick open picks``."""
        if picks in self.picks_map:
            partlist = self.picks_map[picks]
            partlist.display = True
            self._mw.set_entity_active(picks, True)
            # Showing does not retarget the stepper; it only re-enables it for this list.
            self._refresh_stepper()
        else:
            self.show_particles_from_picks(picks)
            self._mw.set_entity_active(picks, True)

    def _hide_picks_entity(self, picks: CopickPicks):
        """Hide a loaded picks entity (no-op if it is not currently loaded)."""
        if picks in self.picks_map:
            partlist = self.picks_map[picks]
            partlist.display = False
            self._mw.set_entity_active(picks, False)
            # Hiding never retargets the stepper. If this is the stepped list, drop the active
            # particle; the stepper stays disabled until the list is shown again.
            if partlist is self._stepper_pl:
                self._clear_active_selection(partlist)
                self._active_particle = None
            self._refresh_stepper()

    def show_particles_from_picks(self, picks: CopickPicks):
        from chimerax.geometry import Place, translation

        formats = get_formats(self.session)

        root = picks.run.root
        name = picks.pickable_object_name
        pick_obj = root.get_object(name)

        data = formats["Copick Picks file"].particle_data(self.session, file_name=None, oripix=1, trapix=1)
        # Particles placed in the GUI start at score 1 and instance 0, not ArtiaX's zero fill.
        data = with_new_particle_defaults(data)

        # Fill the ParticleData before constructing the ParticleList.
        points = picks.points if picks.points is not None else []
        for p in points:
            origin, shift, rotation = point_pose(p)
            instance_id, score = point_identity(p)
            part = data.new_particle()
            part.origin = translation(tuple(origin))
            part.translation = translation(tuple(shift))
            part.rotation = Place(matrix=np.hstack([rotation, np.zeros((3, 1))]))
            part["score"] = score
            part["instance_id"] = instance_id

        partlist = ParticleList(name, self.session, data)
        self.picks_map[picks] = partlist

        partlist.radius = 40
        partlist.selected = False

        volume = None
        if pick_obj is not None:
            partlist.color = np.array(pick_obj.color)

            if pick_obj.zarr() is not None and len(pick_obj.zarr()) > 0:
                model, msg = open_ome_zarr_from_store(self.session, pick_obj.zarr(), name)
                model = model[0]
                volume = model.child_models()[0]
            else:
                volume = None

        # Have to call this now to set before OPTIONS_PARTLIST_CHANGED is triggered
        partlist.editing_locked = picks.from_tool or picks.read_only

        self.session.ArtiaX.add_particlelist(partlist)

        if pick_obj.radius is not None:
            partlist.radius = pick_obj.radius

        # Filaments: one colour per filament, so neighbouring filaments can be told apart.
        by_instance = getattr(getattr(self, "settings", None), "color_picks_by_instance", False)
        if pick_obj is not None and (is_filament(pick_obj) or by_instance) and partlist.size > 0:
            partlist.particle_colors = instance_colors(
                [p["instance_id"] for _id, p in partlist.data],
                pick_obj.color,
                dtype=np.uint8,
            )

        if volume is not None:
            reg = volume.region
            reg = (reg[0], reg[1], (1, 1, 1))
            volume.region = reg
            partlist.attach_display_model(volume)
            if pick_obj.map_threshold is not None:
                partlist.surface_level = pick_obj.map_threshold

        if not picks.trust_orientation:
            partlist.hide_surfaces()
            partlist.show_markers()

        if picks.trust_orientation and volume is None:
            partlist.show_axes()
            partlist.show_markers()

        if picks.trust_orientation and volume is not None:
            partlist.hide_markers()
            partlist.hide_axes()

        if picks.from_tool or picks.read_only:
            lock_particlelist([partlist], True, "all", True)

        run(self.session, "artiax cap true", log=False)

        if partlist.selected_particles is not None:
            partlist.selected_particles = False

        # ArtiaX made the new list current (OPTIONS_PARTLIST_CHANGED); make sure the stepper
        # is bound to it and shows its final particle count.
        self._sync_stepper()

    def activate_particles(self, index: QModelIndex):
        # Only on valid indices
        if not index.isValid():
            return

        # Get entity from unified table model
        model = index.model()
        entity = model.get_entity(index)

        if not isinstance(entity, CopickPicks):
            return

        # Only if particle list exists
        if entity not in self.picks_map:
            return

        # The stepper follows the ArtiaX options list (OPTIONS_PARTLIST_CHANGED). Re-clicking
        # the list that is already current keeps the stepper position.
        self.session.ArtiaX.selected_partlist = self.picks_map[entity].id
        self.session.ArtiaX.options_partlist = self.picks_map[entity].id
        self._sync_stepper()

    ######################
    # Particle stepper #
    ######################
    # The stepper always steps the *current* ArtiaX particle list (``options_partlist``), as
    # long as it is one of copick's lists. Positions are read live from that list (no
    # snapshot), so picking/removing particles is reflected immediately. ``_active_particle``
    # holds the active particle *ID*; its index is derived on demand.

    def _current_partlist(self) -> Optional[ParticleList]:
        """The ArtiaX options particle list, if it is a live copick-managed list."""
        artia = getattr(self.session, "ArtiaX", None)
        if artia is None or artia.options_partlist is None:
            return None
        pl = artia.partlists.get(artia.options_partlist)
        if pl is None or pl.deleted:
            return None
        if not any(pl is p for p in self.picks_map.values()):
            return None
        return pl

    def _picks_for_partlist(self, pl: ParticleList) -> Optional[CopickPicks]:
        for picks, p in self.picks_map.items():
            if p is pl:
                return picks
        return None

    def _stepper_name(self, pl: ParticleList) -> str:
        picks = self._picks_for_partlist(pl)
        name = pl.name if picks is None else f"{picks.pickable_object_name} · {picks.user_id}/{picks.session_id}"
        return name if pl.display else f"{name} (hidden)"

    def _active_index(self, pl: Optional[ParticleList] = None) -> Optional[int]:
        pl = pl if pl is not None else self._stepper_pl
        if pl is None or pl.deleted or self._active_particle is None:
            return None
        ids = list(pl.particle_ids) if pl.size > 0 else []
        try:
            return ids.index(self._active_particle)
        except ValueError:
            return None

    def _refresh_stepper(self):
        """Push the current stepper state (list name, position, total) to the widget."""
        pl = self._stepper_pl
        if pl is None or pl.deleted:
            self._stepper_pl = None
            self._active_particle = None
            self._stepper_count = 0
            self._mw.set_stepper(None, 0, None, enabled=False)
            return

        total = int(pl.size)
        index = self._active_index(pl)
        if index is None:
            self._active_particle = None
        self._stepper_count = total
        self._mw.set_stepper(self._stepper_name(pl), total, index, enabled=bool(pl.display) and total > 0)

    def _clear_active_selection(self, pl: Optional[ParticleList]):
        """Deselect ``pl``'s stepper particle, unless the user has a larger selection there."""
        if pl is None or pl.deleted or pl.size == 0 or self._active_particle is None:
            return
        sel = pl.selected_particles
        if sel is None:
            return
        ids = pl.particle_ids
        if int(sel.sum()) == 1 and ids[sel][0] == self._active_particle:
            pl.selected_particles = False

    def _sync_stepper(self):
        """Bind the stepper to the current ArtiaX list (no-op if it is already bound)."""
        pl = self._current_partlist()
        if pl is not self._stepper_pl:
            self._clear_active_selection(self._stepper_pl)
            self._stepper_pl = pl
            self._active_particle = None
            if pl is not None and self.spotlight.enabled:
                # Defer: a freshly loaded list is still being configured by
                # show_particles_from_picks when ArtiaX fires OPTIONS_PARTLIST_CHANGED.
                self.session.ui.thread_safe(self._autostart_spotlight, post_event=True)
        self._refresh_stepper()

    def _autostart_spotlight(self):
        """With spotlight on, jump to the first particle when the stepper is idle."""
        if not self.spotlight.enabled or self._active_particle is not None:
            return
        pl = self._stepper_pl
        if pl is None or pl.deleted or pl.size == 0 or not pl.display:
            return
        self.go_to(0)

    def _on_options_partlist_changed(self, name: str = None, data: Any = None):
        self._sync_stepper()

    def _on_atomic_changes(self, name: str = None, changes: Any = None):
        """Keep the stepper count live while particles are picked or removed (markers are atoms)."""
        pl = self._stepper_pl
        if pl is None:
            return
        if pl.deleted:
            self._sync_stepper()
            return
        stale = self._active_particle is not None and self._active_particle not in pl.data
        if stale or int(pl.size) != self._stepper_count:
            if stale:
                self._active_particle = None
            self._refresh_stepper()

    def go_to(self, index: int):
        """Activate particle ``index`` (0-based, clamped) of the stepper list and focus it."""
        self._sync_stepper()
        pl = self._stepper_pl
        if pl is None or pl.size == 0 or not pl.display:
            self._refresh_stepper()
            return

        ids = pl.particle_ids
        index = max(0, min(int(index), len(ids) - 1))
        pid = ids[index]

        pl.selected_particles = ids == pid
        if not (self.spotlight.enabled and self.spotlight.hide_particles):
            # All particles stay visible; just make sure the active one is displayed. (With
            # the spotlight hiding out-of-sphere particles, it manages the masks itself.)
            displayed = pl.displayed_particles
            if displayed is not None and not displayed[index]:
                displayed = displayed.copy()
                displayed[index] = True
                pl.displayed_particles = displayed

        self._active_particle = pid
        self._refresh_stepper()
        self.focus_particle()

    def go_to_particle(self, pl: ParticleList, pid: str):
        """Make ``pl`` the current list (if needed) and activate particle ``pid``."""
        if pl is None or pl.deleted or pid not in pl.data:
            return
        if pl is not self._stepper_pl:
            artia = self.session.ArtiaX
            artia.selected_partlist = pl.id
            artia.options_partlist = pl.id
            self._sync_stepper()
        self.go_to(list(pl.particle_ids).index(pid))

    @property
    def active_particle(self) -> Optional[int]:
        """0-based index of the active particle in the stepper list, or ``None``."""
        return self._active_index()

    @active_particle.setter
    def active_particle(self, value: Optional[int]):
        if value is None:
            self._clear_active_selection(self._stepper_pl)
            self._active_particle = None
            self._refresh_stepper()
            return
        self.go_to(value)

    def next_particle(self):
        self._sync_stepper()
        pl = self._stepper_pl
        if pl is None or pl.size == 0:
            return
        index = self._active_index(pl)
        self.go_to(0 if index is None else index + 1)

    def prev_particle(self):
        self._sync_stepper()
        pl = self._stepper_pl
        if pl is None or pl.size == 0:
            return
        index = self._active_index(pl)
        self.go_to(pl.size - 1 if index is None else index - 1)

    def focus_particle(self):
        pl = self._stepper_pl
        if pl is None or pl.deleted:
            return

        ap = self._active_particle
        if ap is None or ap not in pl.data:
            return

        part = pl.data[ap]
        self.focus_xyz((part["pos_x"], part["pos_y"], part["pos_z"]), radius=pl.radius)

        if self.spotlight.enabled:
            self.spotlight.on_active_particle((part["pos_x"], part["pos_y"], part["pos_z"]))

    def focus_xyz(self, xyz, radius: float = 50.0):
        """Move the slab / orthoplanes to a point (Angstrom) and centre the camera on it."""
        part = {"pos_x": float(xyz[0]), "pos_y": float(xyz[1]), "pos_z": float(xyz[2])}
        r = float(radius)
        vol = self.active_volume

        # While spotlight is on the source volume is hidden; repositioning its
        # slab/orthoplanes would re-show it via the volume command.
        if not self.spotlight.enabled and vol is not None and not vol.deleted:
            image_mode = vol.rendering_options.image_mode

            if image_mode == "orthoplanes":
                step = vol.region[2]
                vs = vol.data.step
                pp = (
                    int(round(part["pos_x"] / vs[0])),
                    int(round(part["pos_y"] / vs[1])),
                    int(round(part["pos_z"] / vs[2])),
                )
                run(
                    self.session,
                    f"volume #{vol.id_string} colorMode l8 orthoplanes xyz positionPlanes {pp[0]},{pp[1]},{pp[2]} "
                    f"imageMode orthoplanes step {step[0]},{step[1]},{step[2]}",
                    log=False,
                )
            else:
                self.active_volume.normal = [0, 0, 1]
                self.active_volume.slab_position = part["pos_z"]

        run(
            self.session,
            f"view matrix camera 1,0,0,{part['pos_x']},0,1,0,{part['pos_y']},0,0,1,{part['pos_z'] + 100 * r}",
            log=False,
        )
        run(self.session, f"cofr {part['pos_x']},{part['pos_y']},{part['pos_z']}", log=False)

    def remove_particle(self):
        self._sync_stepper()
        pl = self._stepper_pl
        if pl is None or pl.editing_locked:
            return

        index = self._active_index(pl)
        if index is None:
            return

        pl.delete_data([self._active_particle])
        self._active_particle = None

        # Stay in place: the next particle moves up into the removed one's position.
        if pl.size > 0:
            self.go_to(min(index, pl.size - 1))
        else:
            self._refresh_stepper()

    def take_particles(self, index: QModelIndex):
        # Only on valid indices
        if not index.isValid():
            return

        # Only on picks
        item = index.internalPointer()
        if not isinstance(item, TablePicks):
            return

        # Test if already present or not
        # Own user_id
        user_id = self.root.user_id if self.root.user_id is not None else "ArtiaX"

        # Requested object and run
        req_name = item.entity.pickable_object_name
        req_run = item.entity.run

        # Test if present
        cur_picks = req_run.get_picks(user_id=user_id, object_name=req_name)
        if len(cur_picks) > 0:
            np = cur_picks[0]
            # The list is redrawn from storage below, so unsaved edits in it are stored first.
            if np in self.picks_map:
                self.store()
            # Both sets number their filaments from 1; offsetting keeps unrelated filaments apart.
            req_obj = self.root.get_object(req_name)
            np = append_no_duplicates(item.entity, np, offset_ids=req_obj is not None and is_filament(req_obj))
        else:
            np = req_run.new_picks(user_id=user_id, object_name=req_name, session_id="19")
            np.meta.trust_orientation = item.entity.trust_orientation
            np.points = deepcopy(item.entity.points)
            self._mw.update_picks_table()

        np.store()

        if item.entity in self.picks_map:
            self.picks_map[item.entity].display = False
            item.is_active = False

        if np in self.picks_map:
            self.picks_map[np].delete()
            self.picks_map.pop(np)

        self._mw._picks_table.set_view(req_run)
        self.show_particles_from_picks(np)
        self._mw.set_entity_active(np, True)

    def duplicate_particles(self, index: QModelIndex, user_id: str = "", session_id: str = ""):
        """Duplicate a selected pick entity to create a new user pick.

        Empty user_id/session_id fall back to the root user and "<session>-copy-1".
        """
        # Only on valid indices
        if not index.isValid():
            return

        # Get entity from unified table model
        model = index.model()
        entity = model.get_entity(index)

        if not isinstance(entity, CopickPicks):
            return

        # Store all the picks
        self.store()

        if not user_id:
            user_id = self.root.user_id if self.root.user_id is not None else "ArtiaX"

        # Create new pick with same object and run but different session
        req_run = entity.run
        object_name = entity.pickable_object_name
        if not session_id:
            session_id = f"{entity.session_id}-copy-1"

        # Create new picks
        try:
            np = req_run.new_picks(user_id=user_id, object_name=object_name, session_id=session_id)
        except ValueError:
            self.session.logger.warning(
                f"Cannot duplicate: picks for {object_name} already exist for user "
                f"'{user_id}' in session '{session_id}'. Choose a different session ID.",
            )
            return
        np.meta.trust_orientation = entity.trust_orientation
        np.points = deepcopy(entity.points)
        np.store()

        # Update UI
        self._mw.update_picks_table()
        self.show_particles_from_picks(np)
        self._mw.set_entity_active(np, True)

    def new_particles(self, object_name: str, user_id: str, session_id: str):
        """Create a new empty pick entity"""
        if not self.active_volume:
            return

        # Get the current run from active volume
        req_run = self.active_volume.copick_tomo.voxel_spacing.run

        # Create new empty picks
        np = req_run.new_picks(user_id=user_id, object_name=object_name, session_id=session_id)
        np.points = []  # Start with empty points
        np.store()

        # Update UI
        self._mw.update_picks_table()

        # Show the particles (this will create the particle list and add it to the picks_map)
        self.show_particles_from_picks(np)
        self._mw.set_entity_active(np, True)

        # Set mouse mode to "mark plane" (pick on plane)
        run(self.session, "ui mousemode right 'mark plane'", log=False)

    def _duplicate_entity(self, index: QModelIndex, user_id: str, session_id: str, object_type: str) -> Any:
        """Copy the filament set, mesh or segmentation at ``index`` to a new user / session.

        Empty user_id/session_id fall back to the root user and "<session>-copy-1". Returns the copy, or None (with a
        warning in the log) if the target already exists or the copy failed.
        """
        if not index.isValid():
            return None
        entity = index.model().get_entity(index)
        if entity is None or copick_object_type(entity) != object_type:
            return None

        self.store()  # write pending edits first, so the copy includes them

        if not user_id:
            user_id = self.root.user_id if self.root.user_id is not None else "ArtiaX"
        if not session_id:
            session_id = f"{entity.session_id}-copy-1"

        from copick.ops.manage import copy_copick_objects

        source = serialize_copick_uri(entity)
        name, rest = source.split(":", 1)
        suffix = rest[rest.index("@") :] if "@" in rest else ""  # voxel size and segmentation type
        target = f"{name}:{user_id}/{session_id}{suffix}"
        kind = {"mesh": "mesh", "segmentation": "segmentation", "filaments": "filament set"}[object_type]
        try:
            result = copy_copick_objects(self.root, object_type, source, target, run_name=entity.run.name)
        except ValueError as e:
            result = {"copied": 0, "errors": [str(e)]}
        if not result["copied"]:
            reason = "; ".join(result["errors"]) or "nothing was copied"
            self.session.logger.warning(
                f"Cannot duplicate the {kind} {source} as {target} ({reason}). Choose a different session ID.",
            )
            return None

        run_ = entity.run
        if object_type == "filaments":
            copies = run_.get_filaments(object_name=name, user_id=user_id, session_id=session_id)
        elif object_type == "mesh":
            copies = run_.get_meshes(object_name=name, user_id=user_id, session_id=session_id)
        else:
            copies = [
                s
                for s in run_.get_segmentations(
                    name=name,
                    user_id=user_id,
                    session_id=session_id,
                    is_instance=None,
                    is_panoptic=None,
                )
                if s.voxel_size == entity.voxel_size and segmentation_type_of(s) == segmentation_type_of(entity)
            ]
        self.session.logger.info(f"copick: duplicated the {kind} {source} as {target}")
        return copies[0] if copies else None

    def duplicate_filaments(self, index: QModelIndex, user_id: str = "", session_id: str = ""):
        """Duplicate a filament set to a new user / session, and show the copy."""
        copy = self._duplicate_entity(index, user_id, session_id, "filaments")
        self._mw.update_filaments_table()
        if copy is not None:
            self._show_filaments_entity(copy)

    def duplicate_mesh(self, index: QModelIndex, user_id: str = "", session_id: str = ""):
        """Duplicate a mesh to a new user / session, and show the copy."""
        copy = self._duplicate_entity(index, user_id, session_id, "mesh")
        self._mw.update_meshes_table()
        if copy is not None:
            self._show_mesh_entity(copy)

    def new_mesh(self, object_name: str, user_id: str, session_id: str):
        """Placeholder for new mesh creation"""
        # TODO: Implement new mesh creation logic
        pass

    def duplicate_segmentation(self, index: QModelIndex, user_id: str = "", session_id: str = ""):
        """Duplicate a segmentation (keeping its type and voxel size) to a new user / session, and show the copy."""
        copy = self._duplicate_entity(index, user_id, session_id, "segmentation")
        self._mw.update_segmentations_table()
        if copy is not None:
            self._show_segmentation_entity(copy)

    def new_segmentation(self, object_name: str, user_id: str, session_id: str):
        """Start a new (empty) instance segmentation of ``object_name`` at the active tomogram's voxel spacing and
        switch to the paint mouse mode."""
        if not object_name:
            return
        try:
            self.segmentations.start_editing(object_name=object_name, user_id=user_id, session_id=session_id)
        except ValueError as e:
            self.session.logger.error(f"copick: {e}")

    ######################
    # Delete actions #
    ######################
    def delete_particles(self, index: QModelIndex):
        """Delete selected picks"""
        # Only on valid indices
        if not index.isValid():
            return

        # Get entity from unified table model
        model = index.model()
        entity = model.get_entity(index)

        if not isinstance(entity, CopickPicks):
            return

        try:
            # Get the run that contains this picks entity
            run = entity.run

            # Delete using the copick API
            run.delete_picks(
                object_name=entity.pickable_object_name,
                user_id=entity.user_id,
                session_id=entity.session_id,
            )

            # Remove from local tracking if it exists
            if entity in self.picks_map:
                particle_list = self.picks_map[entity]
                del self.picks_map[entity]
                particle_list.delete()
                self._sync_stepper()

            # Update the UI
            self._mw.update_picks_table()

        except Exception as e:
            self.session.logger.error(f"Failed to delete picks: {e}")

    def delete_mesh(self, index: QModelIndex):
        """Delete selected mesh"""
        # Only on valid indices
        if not index.isValid():
            return

        # Get entity from unified table model
        model = index.model()
        entity = model.get_entity(index)

        if not isinstance(entity, CopickMesh):
            return

        try:
            # Get the run that contains this mesh entity
            run = entity.run

            # Delete using the copick API
            run.delete_meshes(
                object_name=entity.pickable_object_name,
                user_id=entity.user_id,
                session_id=entity.session_id,
            )

            # Remove from local tracking if it exists
            if entity in self.mesh_map:
                surface = self.mesh_map[entity]
                surface.delete()
                del self.mesh_map[entity]

            # Update the UI
            self._mw._meshes_table.update()

        except Exception as e:
            self.session.logger.error(f"Failed to delete mesh: {e}")

    def delete_segmentation(self, index: QModelIndex):
        """Delete selected segmentation"""
        # Only on valid indices
        if not index.isValid():
            return

        # Get entity from unified table model
        model = index.model()
        entity = model.get_entity(index)

        if not isinstance(entity, CopickSegmentation):
            return

        try:
            # Get the run that contains this segmentation entity
            run = entity.run

            # Delete using the copick API, restricted to this segmentation's type: a binary and an instance
            # segmentation can share name, user, session and voxel size.
            run.delete_segmentations(
                user_id=entity.user_id,
                session_id=entity.session_id,
                name=entity.name,
                voxel_size=entity.voxel_size,
                **segmentation_type_flags(segmentation_type_of(entity)),
            )

            # Remove from local tracking if it exists
            if entity in self.seg_map:
                volume = self.seg_map[entity]
                volume.delete()
                del self.seg_map[entity]
            self.segmentations.forget(entity)

            # Update the UI
            self._mw._segmentations_table.update()

        except Exception as e:
            self.session.logger.error(f"Failed to delete segmentation: {e}")

    ########################
    # Segmentation actions #
    ########################
    def show_segmentation(self, index: QModelIndex):
        # Only on valid indices
        if not index.isValid():
            return

        # Get entity from unified table model
        model = index.model()
        entity = model.get_entity(index)

        if not isinstance(entity, CopickSegmentation):
            return

        will_show = not self.segmentation_shown(entity)
        verb = "copick open segmentation" if will_show else "copick hide segmentation"
        log_equivalent_command(self.session, build_command(verb, serialize_copick_uri(entity)))
        (self._show_segmentation_entity if will_show else self._hide_segmentation_entity)(entity)

    def segmentation_shown(self, seg: CopickSegmentation) -> bool:
        if segmentation_type_of(seg) in ("instance", "panoptic"):
            model = self.segmentations.models.get(seg)
            return model is not None and not model.deleted and model.display
        return seg in self.seg_map and self.seg_map[seg].display

    def _show_segmentation_entity(self, seg: CopickSegmentation):
        """Load (if needed) and show a segmentation. Shared by UI + ``copick open segmentation``."""
        if segmentation_type_of(seg) in ("instance", "panoptic"):
            self.segmentations.show(seg)
            self._mw.set_entity_active(seg, True)
            return
        if seg in self.seg_map:
            self.seg_map[seg].display = True
            self._mw.set_entity_active(seg, True)
        else:
            self.show_volume_from_segmentation(seg)
            self._mw.set_entity_active(seg, True)

    def _hide_segmentation_entity(self, seg: CopickSegmentation):
        """Hide a loaded segmentation (no-op if it is not currently loaded)."""
        if segmentation_type_of(seg) in ("instance", "panoptic"):
            self.segmentations.hide(seg)
            self._mw.set_entity_active(seg, False)
            return
        if seg in self.seg_map:
            self.seg_map[seg].display = False
            self._mw.set_entity_active(seg, False)

    def show_volume_from_segmentation(self, seg: CopickSegmentation):
        # Instance and panoptic segmentations are label maps: one surface per instance / segment.
        if segmentation_type_of(seg) in ("instance", "panoptic"):
            self.segmentations.show(seg)
            return

        root = seg.run.root
        name = seg.name

        model, msg = open_ome_zarr_from_store(self.session, seg.zarr(), name)
        model = model[0]

        vol = model.child_models()[0]
        self.session.models.add([vol])

        # ArtiaX creates a new volume object, so we need to use that one instead of the zarr model
        seg_vol = self.session.ArtiaX.import_tomogram(vol)
        self.session.ArtiaX.options_tomogram = self.active_volume.id
        self.seg_map[seg] = seg_vol

        # Make appear as surface with correct colormap
        run(self.session, f"volume #{seg_vol.id_string} style surface", log=False)
        run(self.session, f"volume #{seg_vol.id_string} level 0.5", log=False)
        run(self.session, f"volume #{seg_vol.id_string} step 1", log=False)

        if seg.is_multilabel:
            offset = seg_vol.data.step[1] * -2.0
            run(
                self.session,
                f"color sample #{seg_vol.id_string} map #{seg_vol.id_string} palette {self.palette_command} offset {offset}",
                log=True,
            )
        else:
            obj_name = seg.name
            pick_obj = root.get_object(obj_name)
            mods = [seg_vol]
            mods.extend(seg_vol.child_models())
            for m in mods:
                m.color = np.array(pick_obj.color)
            #seg_vol.color = np.array(pick_obj.color)
            #print(seg_vol.child_models())

    ####################
    # Annotate window  #
    ####################
    def annotate(self, page: Optional[str] = None, create: bool = True):
        """The Copick Annotate window (filament tracing, instance editing, instance browsing); shown on ``page``
        (``"filaments"``, ``"instances"`` or ``"picks"``) if given."""
        from .ui.annotate_tool import get_annotate_tool

        tool = get_annotate_tool(self.session, create=create)
        if tool is not None and page is not None:
            tool.show_page(page)
        return tool

    ####################
    # Filament actions #
    ####################
    def active_run(self):
        """The run of the shown tomogram, or None."""
        vol = self.active_volume
        if vol is None or vol.deleted or not hasattr(vol, "copick_tomo"):
            return None
        return vol.copick_tomo.voxel_spacing.run

    def show_filaments(self, index: QModelIndex):
        if not index.isValid():
            return
        entity = index.model().get_entity(index)
        if entity is None:
            return
        will_show = not self.filaments.is_shown(entity)
        verb = "copick open filaments" if will_show else "copick hide filaments"
        log_equivalent_command(self.session, build_command(verb, serialize_copick_uri(entity)))
        (self._show_filaments_entity if will_show else self._hide_filaments_entity)(entity)

    def activate_filaments(self, index: QModelIndex):
        if not index.isValid():
            return
        entity = index.model().get_entity(index)
        if entity is not None and entity in self.filaments.entries:
            self.filaments.set_active(entity)

    def _show_filaments_entity(self, filaments):
        self.filaments.show(filaments)
        self._mw.set_entity_active(filaments, True)

    def _hide_filaments_entity(self, filaments):
        self.filaments.hide(filaments)
        self._mw.set_entity_active(filaments, False)

    def new_filaments(self, object_name: str, user_id: str, session_id: str):
        """Start a new filament set in the active run and switch to the trace mouse mode."""
        if not object_name:
            return
        try:
            self.filaments.new(object_name, user_id, session_id)
        except ValueError as e:
            self.session.logger.error(f"copick: {e}")

    def delete_filaments(self, index: QModelIndex):
        if not index.isValid():
            return
        entity = index.model().get_entity(index)
        if entity is None:
            return
        try:
            self.filaments.delete_entity(entity)
            entity.delete()
            self._mw.update_filaments_table()
        except Exception as e:
            self.session.logger.error(f"Failed to delete filaments: {e}")

    def reload_picks_entity(self, picks: CopickPicks):
        """Redraw a picks set from storage (after it was rewritten, e.g. picks sampled from filaments)."""
        shown = False
        for p in list(self.picks_map):
            if (
                p.pickable_object_name == picks.pickable_object_name
                and p.user_id == picks.user_id
                and (p.session_id == picks.session_id)
            ):
                shown = self.picks_map[p].display
                self.picks_map.pop(p).delete()
        self._mw.update_picks_table()
        if shown:
            self.show_particles_from_picks(picks)
            self._mw.set_entity_active(picks, True)

    ##########################
    # Instances (browsing) #
    ##########################
    def instance_mask(self, pl) -> Any:
        """Particles of a list shown by the instance browser (True = all)."""
        mask = self.instance_masks.get(pl)
        if mask is None or len(mask) != pl.size:
            return True if pl.size == 0 else np.ones(pl.size, dtype=bool)
        return mask

    def set_pick_instances_visible(self, picks: CopickPicks, ids) -> None:
        """Show only the particles of ``picks`` whose instance ID is in ``ids``."""
        pl = self.picks_map.get(picks)
        if pl is None or pl.deleted or pl.size == 0:
            return
        ids = {int(i) for i in ids}
        mask = np.array([int(p["instance_id"]) in ids for _id, p in pl.data], dtype=bool)
        self.instance_masks[pl] = mask
        # With the spotlight hiding particles it combines this mask with its sphere on the next update.
        if not (self.spotlight.enabled and self.spotlight.hide_particles):
            pl.displayed_particles = mask

    def focus_pick_instance(self, picks: CopickPicks, instance_id: int) -> None:
        pl = self.picks_map.get(picks)
        if pl is None or pl.deleted:
            return
        for pid, p in pl.data:
            if int(p["instance_id"]) == int(instance_id):
                self.go_to_particle(pl, pid)
                return

    def set_color_picks_by_instance(self, picks: CopickPicks, on: bool) -> None:
        pl = self.picks_map.get(picks)
        if pl is None or pl.deleted or pl.size == 0:
            return
        obj = self.root.get_object(picks.pickable_object_name)
        base = np.asarray(obj.color if obj is not None and obj.color else (255, 255, 255, 255), dtype=np.uint8)
        ids = [p["instance_id"] for _id, p in pl.data]
        pl.particle_colors = instance_colors(ids, base, dtype=np.uint8) if on else np.tile(base, (len(ids), 1))

    ################
    # Mesh actions #
    ################
    def show_mesh(self, index: QModelIndex):
        # Only on valid indices
        if not index.isValid():
            return

        # Get entity from unified table model
        model = index.model()
        entity = model.get_entity(index)

        if not isinstance(entity, CopickMesh):
            return

        will_show = not self.mesh_map[entity].display if entity in self.mesh_map else True
        verb = "copick open mesh" if will_show else "copick hide mesh"
        log_equivalent_command(self.session, build_command(verb, serialize_copick_uri(entity)))
        (self._show_mesh_entity if will_show else self._hide_mesh_entity)(entity)

    def _show_mesh_entity(self, mesh: CopickMesh):
        """Load (if needed) and show a mesh. Shared by UI + ``copick open mesh``."""
        if mesh in self.mesh_map:
            self.mesh_map[mesh].display = True
            self._mw.set_entity_active(mesh, True)
        else:
            self.show_surf_from_mesh(mesh)
            self._mw.set_entity_active(mesh, True)

    def _hide_mesh_entity(self, mesh: CopickMesh):
        """Hide a loaded mesh (no-op if it is not currently loaded)."""
        if mesh in self.mesh_map:
            self.mesh_map[mesh].display = False
            self._mw.set_entity_active(mesh, False)

    def show_surf_from_mesh(self, mesh: CopickMesh):
        root = mesh.run.root
        obj_name = mesh.pickable_object_name

        tm_mesh = ensure_mesh(mesh.load())
        surf = Surface(obj_name, self.session)
        surf.set_geometry(
            vertices=tm_mesh.vertices.copy(),
            normals=tm_mesh.vertex_normals.copy(),
            triangles=tm_mesh.faces.astype(np.int32),
        )
        self.session.models.add([surf])
        self.mesh_map[mesh] = surf

        pick_obj = root.get_object(obj_name)
        col = np.array(pick_obj.color)
        surf.color = col

    def _on_selection_changed(self, *_args) -> None:
        filaments = getattr(self, "filaments", None)
        if filaments is not None:
            filaments.on_scene_selection_changed()

    def _on_model_selection_changed(self, _trigger_name, model) -> None:
        # Many models can change at once (select clear): check the filament selection once, after they are done.
        if getattr(model, "copick_filament_id", None) is None or getattr(self, "_selection_check_pending", False):
            return
        self._selection_check_pending = True
        from Qt.QtCore import QTimer

        def check():
            self._selection_check_pending = False
            self._on_selection_changed()

        QTimer.singleShot(0, check)

    def _on_mouse_mode_set(self, _trigger_name, data) -> None:
        filaments = getattr(self, "filaments", None)
        if filaments is not None:
            filaments.on_mouse_mode_set(*data)

    def delete(self):
        self.store()

        if getattr(self, "spotlight", None):
            self.spotlight.shutdown()

        annotate = getattr(self, "_annotate", None)
        if annotate is not None:
            annotate.delete()
        filaments, mw = getattr(self, "filaments", None), getattr(self, "_mw", None)
        if filaments is not None and mw is not None and mw.refresh_filament_stepper in filaments.listeners:
            filaments.listeners.remove(mw.refresh_filament_stepper)

        # Remove trigger handlers so they don't fire into this (deleted) tool, e.g. during
        # close session or after a close/reopen cycle (the Session object persists).
        for h in getattr(self, "_trigger_handlers", []):
            self.session.triggers.remove_handler(h)
        self._trigger_handlers = []

        artiax = getattr(self.session, "ArtiaX", None)
        if artiax is not None:
            for h in getattr(self, "_artiax_trigger_handlers", []):
                artiax.triggers.remove_handler(h)
        self._artiax_trigger_handlers = []

        if getattr(self, "_atomic_changes_handler", None) is not None:
            from chimerax.atomic import get_triggers as get_atomic_triggers

            get_atomic_triggers().remove_handler(self._atomic_changes_handler)
            self._atomic_changes_handler = None

        super().delete()

    @property
    def show_info(self):
        return self._show_info_label

    @show_info.setter
    def show_info(self, value: bool):
        self._show_info_label = value
        self.mouse_info_label.display = value
        self.object_info_label.display = value

    @property
    def mouse_info_label(self):
        from .misc.labelops import get_label_model

        return get_label_model(self.session, "mouse_info")

    @property
    def object_info_label(self):
        from .misc.labelops import get_label_model

        return get_label_model(self.session, "object_info")

    def _update_mouse_info_label(self, name: str = None, data: Tuple[Any] = None):
        if name is None and data is None:
            mb = self.session.ui.mouse_modes.bindings
            right_mode = [b.mode for b in mb if b.button == "right" and not b.modifiers]
            mode = right_mode[0].name if right_mode else ""
            run(
                self.session,
                f"2dlabel create mouse_info text 'Press ? for help | right mouse: {mode}'"
                f" bold true xpos 0.05 ypos 0.95",
                log=False,
            )

        if name == "set mouse mode":
            # Skip if the mouse_info 2D label is gone (e.g. during close session).
            if self.mouse_info_label is None:
                return

            button, _, mode = data
            if button == "right":
                run(
                    self.session,
                    f"2dlabel mouse_info text 'Press ? for help | right mouse: {mode.name}' visibility {self._show_info_label}",
                    log=False,
                )

    def _update_object_info_label(self, name: str = None, data: Tuple[Any] = None):
        if name is None and data is None:
            run(
                self.session,
                "2dlabel create object_info text 'Particles shown | Current Object: None | Editable: No' "
                "bold true xpos 0.05 ypos 0.02 size 14",
                log=False,
            )

        if name == OPTIONS_PARTLIST_CHANGED:
            # During close session the object_info 2D label may already be deleted; skip
            # the update so the 2dlabel command doesn't error on a missing label.
            if self.object_info_label is None:
                return

            artia = self.session.ArtiaX

            visibility = "shown" if artia.partlists.display else "hidden"

            if artia.options_partlist is not None:
                pl = artia.partlists.get(artia.options_partlist)
                obj_name = pl.name
                editable = "Yes" if not pl.editing_locked else "No"
            else:
                obj_name = "None"
                editable = "No"

            run(
                self.session,
                f"2dlabel object_info text 'Particles {visibility} | Current Object: {obj_name} | "
                f"Editable: {editable}' bold true xpos 0.05 ypos 0.02 size 14",
                log=False,
            )

    def edit_object_types(self):
        """Show dialog to edit and manage PickableObject types in the configuration"""
        if self.root is None:
            from Qt.QtWidgets import QMessageBox

            QMessageBox.warning(
                self.tool_window.ui_area,
                "No Configuration",
                "No copick configuration loaded. Please start copick with a config file first.",
            )
            return

        from copick_shared_ui.ui.edit_object_types_dialog import EditObjectTypesDialog
        from Qt.QtWidgets import QDialog

        dialog = EditObjectTypesDialog(
            parent=self.tool_window.ui_area,
            existing_objects=self.root.config.pickable_objects,
        )

        if dialog.exec() == QDialog.DialogCode.Accepted:
            try:
                # Check if there are any changes
                if dialog.has_changes():
                    # Get the updated objects list
                    updated_objects = dialog.get_objects()

                    # Replace the config objects
                    self.root.config.pickable_objects = updated_objects

                    # Save the updated config
                    self._save_config()

                    # Reinitialize the UI
                    self._reinitialize_ui()

                    self.session.logger.info("Object types configuration updated successfully")
                else:
                    self.session.logger.info("No changes made to object types")

            except Exception as e:
                from Qt.QtWidgets import QMessageBox

                QMessageBox.critical(
                    self.tool_window.ui_area,
                    "Error Updating Object Types",
                    f"Failed to update object types: {str(e)}",
                )
                self.session.logger.error(f"Error updating object types: {e}")

    def add_object_type(self):
        """Legacy method - redirects to edit_object_types for backwards compatibility"""
        self.edit_object_types()

    def reload_session(self):
        """Reload the current copick session from the config file"""
        if self.root is None or self.config_file is None:
            from Qt.QtWidgets import QMessageBox

            QMessageBox.warning(
                self.tool_window.ui_area,
                "No Configuration",
                "No copick configuration loaded. Please start copick with a config file first.",
            )
            return

        try:
            # Store current state before reloading
            self.store()

            # Reload from config file
            self.from_config_file(self.config_file)

            self.session.logger.info(f"Successfully reloaded copick project from {self.config_file}")

        except Exception as e:
            from Qt.QtWidgets import QMessageBox

            QMessageBox.critical(self.tool_window.ui_area, "Error Reloading", f"Failed to reload session: {str(e)}")
            self.session.logger.error(f"Error reloading session: {e}")

    def _save_config(self):
        """Save the current config to disk"""
        if self.root is None or self.config_file is None:
            from Qt.QtWidgets import QMessageBox

            QMessageBox.warning(
                self.tool_window.ui_area,
                "No Configuration",
                "No copick configuration loaded. Please start copick with a config file first.",
            )
            return

        try:
            # Store current state before reloading
            self.store()

            with open(self.config_file, "w") as f:
                json.dump(self.root.config.model_dump(), f, indent=4)

            self.session.logger.info(f"Configuration saved to {self.config_file}")

        except Exception as e:
            self.session.logger.error(f"Failed to save config: {e}")
            raise

    def _reinitialize_ui(self):
        """Reinitialize the UI components after config changes"""
        try:
            # Store current state before reinitializing
            self.store()

            # Store information about current active volume before closing
            current_run_name = None
            current_voxel_size = None
            current_tomo_type = None
            if self.active_volume and hasattr(self.active_volume, "copick_tomo"):
                tomo = self.active_volume.copick_tomo
                if tomo and tomo.voxel_spacing and tomo.voxel_spacing.run:
                    current_run_name = tomo.voxel_spacing.run.name
                    current_voxel_size = tomo.voxel_spacing.voxel_size
                    current_tomo_type = tomo.tomo_type

            # Close all current objects (tables, tomogram, etc.)
            self.close_all()

            # Close all loaded tomograms
            self.close_all_tomograms()

            # Reload config from file to get fresh root with updated pickable objects
            self.root = copick.from_file(self.config_file)

            # Update the main widget with the new root
            self._mw.set_root(self.root)

            # Update palette command
            self.palette_command = palette_from_root(self.root)

            # If we had an active volume, find the corresponding run in the new root
            # and update table views so dialogs get the updated pickable objects
            if current_run_name:
                updated_run = self.root.get_run(current_run_name)

                if updated_run:
                    # Update all table views with the refreshed run data
                    self._mw.set_tables_run(updated_run)

                    # Reload the previously active tomogram if we have the necessary info
                    if current_voxel_size is not None and current_tomo_type is not None:
                        vs = updated_run.get_voxel_spacing(current_voxel_size)

                        if vs is None:
                            return

                        updated_tomo = vs.get_tomogram(current_tomo_type)

                        if updated_tomo:
                            # Reload the previously shown tomogram and show it
                            self.load_tomo(updated_tomo)
                            self.show_tomogram(_tomo_key(updated_tomo))

        except Exception as e:
            self.session.logger.error(f"Failed to reinitialize UI: {e}")
            raise
