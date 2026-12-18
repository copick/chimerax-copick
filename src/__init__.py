# vim: set expandtab shiftwidth=4 softtabstop=4:
import os

# Make qtpy (used by copick-shared-ui and superqt) bind to the same Qt bindings as
# ChimeraX's own Qt shim (PyQt6 up to ChimeraX 1.12, PySide6 from ChimeraX 1.13 on).
try:
    import Qt as _Qt

    if _Qt.using_pyside6:
        os.environ.setdefault("QT_API", "pyside6")
    elif _Qt.using_pyqt6:
        os.environ.setdefault("QT_API", "pyqt6")
    del _Qt
except ImportError:
    pass

from .version import __version__  # noqa
from chimerax.core.toolshed import BundleAPI


class _MyAPI(BundleAPI):
    api_version = 1

    @staticmethod
    def start_tool(session, bi, ti):
        if ti.name == "Copick":
            from . import tool

            return tool.CopickTool(session, ti.name)
        if ti.name == "Copick Annotate":
            if getattr(session, "copick", None) is None:
                session.logger.warning("Start Copick first (copick start <config>).")
                return None
            from .ui.annotate_tool import get_annotate_tool

            return get_annotate_tool(session)

    @staticmethod
    def register_command(bi, ci, logger):
        logger.status(ci.name)
        # Register all Copick commands
        if "copick" in ci.name:
            from .cmd.core import register_copick

            register_copick(logger)

    @staticmethod
    def run_provider(session, name, mgr, **kw):
        if mgr == session.toolbar:
            from .toolbar.toolbar import run_provider

            run_provider(session, name)


# Create the ``bundle_api`` object that ChimeraX expects.
bundle_api = _MyAPI()
