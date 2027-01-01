"""Helpers for python-for-android Python services."""

import logging

from android.config import JAVA_NAMESPACE, JNI_NAMESPACE

logger = logging.getLogger("AndroidService")

_callbacks = []
_java_callback = None


def _ensure_java_callback():
    global _java_callback
    if _java_callback is not None:
        return

    # Imported lazily so importing this module does not require pyjnius.
    from jnius import PythonJavaClass, java_method, autoclass

    class _TaskRemovedCallback(PythonJavaClass):
        __javainterfaces__ = [JNI_NAMESPACE + '/TaskRemovedCallback']
        __javacontext__ = 'app'

        @java_method('(Landroid/content/Intent;)V')
        def onTaskRemoved(self, rootIntent):
            for callback in list(_callbacks):
                try:
                    callback(rootIntent)
                except Exception:
                    logger.exception('onTaskRemoved callback failed')

    PythonService = autoclass(JAVA_NAMESPACE + '.PythonService')
    _java_callback = _TaskRemovedCallback()
    PythonService.setTaskRemovedCallback(_java_callback)


def add_task_removed_listener(callback):
    """Register ``callback(root_intent)`` for ``Service.onTaskRemoved()``.

    Called on Android's main thread when the user swipes the app's task away
    from recents. Keep the callback short: for non-sticky services, p4a calls
    ``stopSelf()`` right afterwards, which terminates the service process.
    """
    if not callable(callback):
        raise TypeError('task removed listener must be callable')
    _ensure_java_callback()
    if callback not in _callbacks:
        _callbacks.append(callback)
    return callback


def on_task_removed(callback):
    """Decorator form of :func:`add_task_removed_listener`::

        from android.service import on_task_removed

        @on_task_removed
        def handle_swipe_away(root_intent):
            ...
    """
    return add_task_removed_listener(callback)


def remove_task_removed_listener(callback):
    """Unregister a previously registered ``onTaskRemoved`` listener."""
    if callback in _callbacks:
        _callbacks.remove(callback)


def clear_task_removed_listeners():
    """Unregister all ``onTaskRemoved`` listeners."""
    _callbacks.clear()
