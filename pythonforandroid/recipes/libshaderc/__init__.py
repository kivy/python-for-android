import shutil
from os.path import exists, join

from pythonforandroid.recipe import NDKRecipe
from pythonforandroid.util import ensure_dir


class LibShadercRecipe(NDKRecipe):
    version = "ndk"
    url = None
    need_stl_shared = True
    generated_libraries = ["libshaderc_shared.so"]
    built_libraries = {"libshaderc_shared.so": "."}

    def build_arch(self, arch):
        build_dir = self.get_build_dir(arch.arch)
        jni_dir = self.get_jni_dir(arch)
        ensure_dir(jni_dir)

        with open(join(jni_dir, "Application.mk"), "w", encoding="utf-8") as f:
            f.write("APP_STL := c++_shared\n")

        with open(join(jni_dir, "Android.mk"), "w", encoding="utf-8") as f:
            f.write(
                "LOCAL_PATH := $(call my-dir)\n\n"
                "include $(CLEAR_VARS)\n"
                "LOCAL_MODULE := shaderc_shared\n"
                "LOCAL_WHOLE_STATIC_LIBRARIES := shaderc\n"
                "LOCAL_STATIC_LIBRARIES := shaderc_util SPIRV-Tools-opt SPIRV-Tools "
                "glslang OGLCompiler OSDependent SPIRV HLSL\n"
                "LOCAL_LDLIBS := -latomic\n"
                "include $(BUILD_SHARED_LIBRARY)\n\n"
                "$(call import-module,third_party/shaderc)\n"
            )

        super().build_arch(arch)

        out_so = join(build_dir, "libs", arch.arch, "libshaderc_shared.so")
        if not exists(out_so):
            raise RuntimeError(f"Expected {out_so} was not produced by ndk-build")
        shutil.copy2(out_so, join(build_dir, "libshaderc_shared.so"))


recipe = LibShadercRecipe()
