import importlib.util
import os
import sys
from types import ModuleType
from unittest import mock

import pytest


SERVICE_PY = "pythonforandroid/recipes/android/src/android/service.py"


class FakePythonJavaClass:
    """Minimal stand-in for pyjnius.PythonJavaClass."""

    __javainterfaces__ = []
    __javacontext__ = "app"


class TestOnTaskRemoved:
    def setup_method(self):
        self.config = ModuleType("android.config")
        self.config.JAVA_NAMESPACE = "org.kivy.android"
        self.config.JNI_NAMESPACE = "org/kivy/android"

        android_pkg = ModuleType("android")
        android_pkg.__path__ = []

        self.jnius = mock.MagicMock(
            PythonJavaClass=FakePythonJavaClass,
            java_method=lambda *args, **kwargs: (lambda fn: fn),
        )

        self._modules_patcher = mock.patch.dict(
            sys.modules,
            {
                "android": android_pkg,
                "android.config": self.config,
                "jnius": self.jnius,
            },
        )
        self._modules_patcher.start()

        path = os.path.join(os.path.dirname(__file__), "..", SERVICE_PY)
        spec = importlib.util.spec_from_file_location("android.service", path)
        self.service = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.service)

    def teardown_method(self):
        self._modules_patcher.stop()

    def test_registers_java_callback_once(self):
        @self.service.on_task_removed
        def first(root_intent):
            pass

        @self.service.on_task_removed
        def second(root_intent):
            pass

        self.jnius.autoclass.assert_called_once_with("org.kivy.android.PythonService")
        self.jnius.autoclass.return_value.setTaskRemovedCallback.assert_called_once_with(
            self.service._java_callback
        )
        assert self.service._java_callback.__javainterfaces__ == [
            "org/kivy/android/TaskRemovedCallback"
        ]
        assert self.service._java_callback.__javacontext__ == "app"

    def test_callbacks_receive_root_intent(self):
        received = []

        @self.service.on_task_removed
        def first(root_intent):
            received.append(("first", root_intent))

        self.service.add_task_removed_listener(
            lambda root_intent: received.append(("second", root_intent))
        )

        intent = object()
        self.service._java_callback.onTaskRemoved(intent)
        assert received == [("first", intent), ("second", intent)]

    def test_one_failing_callback_does_not_block_others(self):
        received = []

        @self.service.on_task_removed
        def failing(root_intent):
            raise RuntimeError("boom")

        @self.service.on_task_removed
        def working(root_intent):
            received.append(root_intent)

        intent = object()
        self.service._java_callback.onTaskRemoved(intent)
        assert received == [intent]

    def test_remove_and_clear_listeners(self):
        received = []

        def first(root_intent):
            received.append("first")

        def second(root_intent):
            received.append("second")

        self.service.add_task_removed_listener(first)
        self.service.on_task_removed(second)
        self.service._java_callback.onTaskRemoved(None)
        assert received == ["first", "second"]

        self.service.remove_task_removed_listener(first)
        received.clear()
        self.service._java_callback.onTaskRemoved(None)
        assert received == ["second"]

        self.service.clear_task_removed_listeners()
        received.clear()
        self.service._java_callback.onTaskRemoved(None)
        assert received == []

    def test_rejects_non_callable(self):
        with pytest.raises(TypeError, match="must be callable"):
            self.service.add_task_removed_listener("not callable")
