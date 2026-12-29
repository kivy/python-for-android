import os
import tempfile
import unittest
from unittest.mock import patch

from tests.recipes.recipe_ctx import RecipeCtx

SURFACE = "surface {}src_c/surface.c src_c/alphablit.c $(SDL) $(DEBUG)\n"
SIMD_SOURCES = "src_c/simd_blitters_sse2.c src_c/simd_blitters_avx2.c "


class TestPygameRecipe(RecipeCtx, unittest.TestCase):
    """
    TestCase for recipe :mod:`~pythonforandroid.recipes.pygame`
    """
    recipe_name = "pygame"

    def prebuild(self, template, has_simd_sources):
        """
        Runs `prebuild_arch()` on a fake pygame source tree and returns the
        generated `Setup` file.
        """
        with tempfile.TemporaryDirectory() as build_dir:
            os.mkdir(os.path.join(build_dir, "buildconfig"))
            os.mkdir(os.path.join(build_dir, "src_c"))
            template_path = os.path.join(
                build_dir, "buildconfig", "Setup.Android.SDL2.in"
            )
            with open(template_path, "w") as template_file:
                template_file.write(template)
            if has_simd_sources:
                for source in SIMD_SOURCES.split():
                    open(os.path.join(build_dir, source), "w").close()

            self.ctx.bootstrap.build_dir = build_dir
            with patch.object(self.recipe, "get_build_dir", return_value=build_dir), \
                    patch.object(self.recipe, "get_recipe_env", return_value={}), \
                    patch("pythonforandroid.recipe.Recipe.prebuild_arch"):
                self.recipe.prebuild_arch(self.arch)

            with open(os.path.join(build_dir, "Setup")) as setup_file:
                return setup_file.read()

    def test_simd_sources_added(self):
        """
        pygame >= 2.1.3 ships the SIMD blitters as separate files, which its
        Android template doesn't list.
        """
        setup = self.prebuild(SURFACE.format(""), has_simd_sources=True)
        self.assertEqual(setup, SURFACE.format(SIMD_SOURCES))

    def test_simd_sources_missing(self):
        """Older versions, such as the default one, don't have these files."""
        setup = self.prebuild(SURFACE.format(""), has_simd_sources=False)
        self.assertEqual(setup, SURFACE.format(""))

    def test_simd_sources_already_listed(self):
        """A template that already lists the files is left alone."""
        template = SURFACE.format(SIMD_SOURCES)
        setup = self.prebuild(template, has_simd_sources=True)
        self.assertEqual(setup, template)
