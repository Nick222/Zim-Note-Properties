import importlib

__all__ = [
    'NotePropertiesPlugin',
    'NotePropertiesMainWindowExtension',
]


def __getattr__(name):
    if name in __all__:
        plugin = importlib.import_module('.plugin', __name__)
        return getattr(plugin, name)

    raise AttributeError(
        f"module {__name__!r} has no attribute {name!r}"
    )


def __dir__():
    return sorted(set(globals()) | set(__all__))
