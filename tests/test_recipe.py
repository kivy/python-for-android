import os
import pytest
import sh
import sys
import tempfile
import types
import unittest
import warnings
from unittest import mock
from wheel.wheelfile import WheelFile

from pythonforandroid.build import Context
from pythonforandroid.recipe import (
    CythonRecipe, MesonRecipe, PyProjectRecipe, PythonRecipe, Recipe,
    TargetPythonRecipe, import_recipe
)
from pythonforandroid.archs import ArchAarch_64
from pythonforandroid.bootstrap import Bootstrap
from tests.test_bootstrap import BaseClassSetupBootstrap


def patch_logger(level):
    return mock.patch('pythonforandroid.recipe.{}'.format(level))


def patch_logger_info():
    return patch_logger('info')


def patch_logger_debug():
    return patch_logger('debug')


def patch_urlretrieve():
    return mock.patch('pythonforandroid.recipe.urlretrieve')


class DummyRecipe(Recipe):
    pass


class TestRecipe(unittest.TestCase):

    def test_recipe_dirs(self):
        """
        Trivial `recipe_dirs()` test.
        Makes sure the list is not empty and has the root directory.
        """
        ctx = Context()
        recipes_dir = Recipe.recipe_dirs(ctx)
        # by default only the root dir `recipes` directory
        self.assertEqual(len(recipes_dir), 1)
        self.assertTrue(recipes_dir[0].startswith(ctx.root_dir))

    def test_list_recipes(self):
        """
        Trivial test verifying list_recipes returns a generator with some recipes.
        """
        ctx = Context()
        recipes = Recipe.list_recipes(ctx)
        self.assertTrue(isinstance(recipes, types.GeneratorType))
        recipes = list(recipes)
        self.assertIn('python3', recipes)

    def test_get_recipe(self):
        """
        Makes sure `get_recipe()` returns a `Recipe` object when possible.
        """
        ctx = Context()
        recipe_name = 'python3'
        recipe = Recipe.get_recipe(recipe_name, ctx)
        self.assertTrue(isinstance(recipe, Recipe))
        self.assertEqual(recipe.name, recipe_name)
        recipe_name = 'does_not_exist'
        with self.assertRaises(ValueError) as e:
            Recipe.get_recipe(recipe_name, ctx)
        self.assertEqual(
            e.exception.args[0], 'Recipe does not exist: {}'.format(recipe_name))

    def test_import_recipe(self):
        """
        Verifies we can dynamically import a recipe without warnings.
        """
        p4a_root_dir = os.path.dirname(os.path.dirname(__file__))
        name = 'pythonforandroid.recipes.python3'
        pathname = os.path.join(
            *([p4a_root_dir] + name.split('.') + ['__init__.py'])
        )
        with warnings.catch_warnings(record=True) as recorded_warnings:
            warnings.simplefilter("always")
            module = import_recipe(name, pathname)
        assert module is not None
        assert recorded_warnings == []

    def test_download_if_necessary(self):
        """
        Download should happen via `Recipe.download()` only if the recipe
        specific environment variable is not set.
        """
        # download should happen as the environment variable is not set
        recipe = DummyRecipe()
        recipe.ctx = Context()
        recipe.ctx._ndk_api = 36
        with mock.patch.object(Recipe, 'download') as m_download:
            recipe.download_if_necessary()
        assert m_download.call_args_list == [mock.call()]
        # after setting it the download should be skipped
        env_var = 'P4A_test_recipe_DIR'
        env_dict = {env_var: '1'}
        with mock.patch.object(Recipe, 'download') as m_download, mock.patch.dict(os.environ, env_dict):
            recipe.download_if_necessary()
        assert m_download.call_args_list == []

    def test_download_url_not_set(self):
        """
        Verifies that no download happens when URL is not set.
        """
        recipe = DummyRecipe()
        with patch_logger_info() as m_info:
            recipe.download()
        assert m_info.call_args_list == [
            mock.call('Skipping test_recipe download as no URL is set')]

    @staticmethod
    def get_dummy_python_recipe_for_download_tests(good_digests=[], bad_digests=[]):
        """
        Helper method for creating a test recipe used in download tests.
        """
        recipe = DummyRecipe()
        filename = 'Python-3.7.4.tgz'
        url = 'https://www.python.org/ftp/python/3.7.4/{}'.format(filename)
        for bad_digest in bad_digests:
            setattr(recipe, bad_digest + 'sum', 'x')
        if 'sha256' in good_digests:
            recipe.sha256sum = 'd63e63e14e6d29e17490abbe6f7d17afb3db182dbd801229f14e55f4157c4ba3'
        if 'md5' in good_digests:
            recipe.md5sum = '68111671e5b2db4aef7b9ab01bf0f9be'
        if 'blake2b_256' in good_digests:
            recipe.blake2b_256sum = '24a28aeace25e4397edc62ede83790541257e7281cc33539cece84dd3371f640'
        if 'sha512' in good_digests:
            recipe.sha512sum = 'c25a72ad792f7c1b4c2f79faebbe9608d04b04b2fe58ab804cb4732cdaa75ea93d175f5e52b38e91cb6ae0559ea6b645d802c8b6a869584e8bb9b5018367ce3d'
        recipe._url = url
        recipe.ctx = Context()
        return recipe, filename

    def test_download_url_is_set(self):
        """
        Verifies the actual download gets triggered when the URL is set.
        """
        recipe, filename = self.get_dummy_python_recipe_for_download_tests()
        url = recipe.url
        with (
                patch_logger_debug()) as m_debug, (
                mock.patch.object(Recipe, 'download_file')) as m_download_file, (
                mock.patch('pythonforandroid.recipe.touch')) as m_touch, (
                tempfile.TemporaryDirectory()) as temp_dir:
            recipe.ctx.setup_dirs(temp_dir)
            recipe.download()
        assert m_download_file.call_args_list == [mock.call(url, filename)]
        assert m_debug.call_args_list == [
            mock.call(
                'Downloading test_recipe from '
                'https://www.python.org/ftp/python/3.7.4/Python-3.7.4.tgz')]
        assert m_touch.call_count == 1

    def test_hashes(self):
        """
        Verifies digest hashes are enforced.
        """
        with (
                tempfile.TemporaryDirectory()) as temp_dir:
            digests = set(('sha256', 'md5', 'blake2b_256', 'sha512'))
            recipe, filename = self.get_dummy_python_recipe_for_download_tests(
                                   good_digests=digests)
            recipe.ctx.setup_dirs(temp_dir)
            recipe.download()
            for bad_digest in digests:
                good_digests = digests - set([bad_digest])
                recipe, filename = self.get_dummy_python_recipe_for_download_tests(
                                       good_digests=good_digests,
                                       bad_digests=[bad_digest])
                recipe.ctx.setup_dirs(temp_dir)
                with self.assertRaises(ValueError):
                    recipe.download()

    def test_download_file_scheme_https(self):
        """
        Verifies `urlretrieve()` is being called on https downloads.
        """
        recipe, filename = self.get_dummy_python_recipe_for_download_tests()
        url = recipe.url
        with (
                patch_urlretrieve()) as m_urlretrieve, (
                tempfile.TemporaryDirectory()) as temp_dir:
            recipe.ctx.setup_dirs(temp_dir)
            assert recipe.download_file(url, filename) == filename
        assert m_urlretrieve.call_args_list == [
            mock.call(url, filename, mock.ANY)
        ]

    def test_download_file_scheme_https_oserror(self):
        """
        Checks `urlretrieve()` is being retried on `OSError`.
        After a number of retries the exception is re-reaised.
        """
        recipe, filename = self.get_dummy_python_recipe_for_download_tests()
        url = recipe.url
        with (
                patch_urlretrieve()) as m_urlretrieve, (
                mock.patch('pythonforandroid.recipe.time.sleep')) as m_sleep, (
                pytest.raises(OSError)), (
                tempfile.TemporaryDirectory()) as temp_dir:
            recipe.ctx.setup_dirs(temp_dir)
            m_urlretrieve.side_effect = OSError
            assert recipe.download_file(url, filename) == filename
        retry = 5
        expected_call_args_list = [mock.call(url, filename, mock.ANY)] * retry
        assert m_urlretrieve.call_args_list == expected_call_args_list
        expected_call_args_list = [mock.call(2**i) for i in range(retry - 1)]
        assert m_sleep.call_args_list == expected_call_args_list


class TestCythonRecipe:

    @pytest.mark.parametrize('explicit_build_dir', [False, True])
    @pytest.mark.parametrize('library_names', [
        (), ('extension.so', 'nested dir/extension with spaces.SO'),
    ])
    def test_strip_object_files_without_usr_bin_echo(
            self, tmp_path, monkeypatch, explicit_build_dir, library_names):
        """List and strip shared libraries even when /usr/bin/echo is absent."""
        default_build_dir = tmp_path / 'recipe build'
        build_dir = tmp_path / 'custom build' if explicit_build_dir else default_build_dir
        build_dir.mkdir()
        for name in (*library_names, 'ignored.o'):
            library = build_dir / name
            library.parent.mkdir(parents=True, exist_ok=True)
            library.touch()

        strip_log = tmp_path / 'strip.log'
        strip = tmp_path / 'strip'
        strip.write_text(
            '#!/bin/sh\nprintf "%s\\n" "$@" >> "$STRIP_LOG"\n'
        )
        strip.chmod(0o755)
        env = dict(os.environ, STRIP=f'{strip} --strip-unneeded',
                   STRIP_LOG=str(strip_log))

        # Run real find commands, but reproduce the missing executable on Linux
        # as well as macOS. Keep the strip tool harmless and record its inputs.
        real_find = sh.find
        find_results = []

        def find_without_usr_bin_echo(*args, **kwargs):
            args = tuple(
                str(tmp_path / 'missing-echo') if arg == '/usr/bin/echo' else arg
                for arg in args
            )
            result = real_find(*args, **kwargs)
            find_results.append(result)
            return result

        monkeypatch.setattr(sh, 'find', find_without_usr_bin_echo)
        recipe = CythonRecipe()
        monkeypatch.setattr(recipe, 'get_build_dir', lambda arch: str(default_build_dir))
        arch = types.SimpleNamespace(arch='arm64-v8a')
        previous_dir = os.getcwd()
        kwargs = {'build_dir': str(build_dir)} if explicit_build_dir else {}

        recipe.strip_object_files(arch, env, **kwargs)

        expected_paths = {f'./{name}' for name in library_names}
        # Missing -exec programs can produce diagnostics without failing find.
        # Check the actual listing, not just whether the command returned.
        assert set(find_results[0].stdout.decode('utf-8').splitlines()) == expected_paths
        strip_args = strip_log.read_text().splitlines() if strip_log.exists() else []
        assert strip_args[::2] == ['--strip-unneeded'] * len(library_names)
        assert set(strip_args[1::2]) == expected_paths
        assert os.getcwd() == previous_dir

    @pytest.mark.parametrize('with_debug_symbols', [False, True])
    def test_build_cython_components_debug_symbols(self, tmp_path, with_debug_symbols):
        recipe = CythonRecipe()
        recipe.ctx = types.SimpleNamespace(
            hostpython=sys.executable, with_debug_symbols=with_debug_symbols,
        )
        arch = types.SimpleNamespace(arch='arm64-v8a')
        env = {}
        with (
                mock.patch.object(recipe, 'get_recipe_env', return_value=env),
                mock.patch.object(recipe, 'get_build_dir', return_value=str(tmp_path)),
                mock.patch('pythonforandroid.recipe.shprint'),
                mock.patch.object(recipe, 'strip_object_files') as strip):
            recipe.build_cython_components(arch)

        if with_debug_symbols:
            strip.assert_not_called()
        else:
            strip.assert_called_once_with(arch, env)


class TestTargetPythonRecipe(unittest.TestCase):

    def test_major_minor_version_string(self):
        """
        Test that the major_minor_version_string property returns the correct
        string.
        """
        class DummyTargetPythonRecipe(TargetPythonRecipe):
            version = '1.2.3'

        recipe = DummyTargetPythonRecipe()
        assert recipe.major_minor_version_string == '1.2'


class TestMesonRecipe(unittest.TestCase):

    def test_get_recipe_env_command_uses_env_path(self):
        """
        Meson commands can be installed in the hostpython environment without
        being visible on the current Python process PATH.
        """
        with tempfile.TemporaryDirectory() as temp_dir:
            bin_dir = os.path.join(temp_dir, "bin")
            os.mkdir(bin_dir)
            meson_path = os.path.join(bin_dir, "meson")
            with open(meson_path, "w") as file:
                file.write("#!/bin/sh\necho fake meson\n")
            os.chmod(meson_path, 0o755)

            env = {"PATH": bin_dir}
            recipe = MesonRecipe()

            with mock.patch.dict(os.environ, {"PATH": os.devnull}):
                with pytest.raises(sh.CommandNotFound):
                    sh.meson("--version", _env=env)

                meson = recipe.get_meson_command(env)

            assert meson("--version").strip() == "fake meson"


@pytest.fixture
def make_wheel(tmp_path):
    """Create a wheel with matching filename, WHEEL tags, and RECORD hashes."""
    def create(platform='linux_x86_64', build_tag=None):
        wheel_dir = tmp_path / 'built wheels'
        wheel_dir.mkdir()
        source_dir = tmp_path / 'source'
        (source_dir / 'demo').mkdir(parents=True)
        (source_dir / 'demo' / '__init__.py').write_text('value = 42\n')
        dist_info = source_dir / 'demo-1.0.dist-info'
        dist_info.mkdir()
        dist_info.joinpath('WHEEL').write_text(
            'Wheel-Version: 1.0\nGenerator: p4a test\nRoot-Is-Purelib: false\n'
            f'Tag: cp313-cp313-{platform}\n'
            + (f'Build: {build_tag}\n' if build_tag else '')
        )
        parts = ['demo', '1.0']
        if build_tag:
            parts.append(build_tag)
        parts.extend(['cp313', 'cp313', platform])
        wheel_path = wheel_dir / ('-'.join(parts) + '.whl')
        with WheelFile(wheel_path, 'w') as archive:
            archive.write(source_dir / 'demo' / '__init__.py', 'demo/__init__.py')
            archive.write(dist_info / 'WHEEL', 'demo-1.0.dist-info/WHEEL')
        return wheel_path

    return create


@pytest.fixture
def built_wheel(make_wheel):
    return make_wheel()


@pytest.fixture
def wheel_install(tmp_path, monkeypatch):
    export_dir = tmp_path / 'dev wheels'
    saved_dir = tmp_path / 'saved wheels'
    saved_dir.mkdir()
    install_dir = tmp_path / 'installed packages'
    monkeypatch.setenv('P4A_WHEEL_DIR', str(export_dir))
    recipe = PyProjectRecipe()
    recipe.ctx = types.SimpleNamespace(
        ndk_api=21, save_wheel_dir=str(saved_dir),
        get_python_install_dir=lambda arch: str(install_dir),
    )
    arch = types.SimpleNamespace(arch='arm64-v8a')
    return recipe, arch, export_dir, saved_dir, install_dir


def test_install_wheel_retags_and_exports(built_wheel, wheel_install):
    recipe, arch, export_dir, saved_dir, install_dir = wheel_install
    assert ' ' in str(built_wheel.parent)
    recipe.install_wheel(arch, [str(built_wheel)])

    selected = built_wheel.with_name('demo-1.0-cp313-cp313-android_21_arm64_v8a.whl')
    assert not built_wheel.exists()
    assert selected.is_file()
    with WheelFile(selected) as archive:
        assert b'Tag: cp313-cp313-android_21_arm64_v8a\n' in archive.read(
            'demo-1.0.dist-info/WHEEL')
        record = archive.read('demo-1.0.dist-info/RECORD')
        assert b'demo-1.0.dist-info/WHEEL,sha256=' in record
        assert b'demo/__init__.py,sha256=' in record
        for entry in archive.filelist:
            if not entry.is_dir():
                archive.read(entry.filename)  # validates every RECORD hash
    assert (export_dir / selected.name).read_bytes() == selected.read_bytes()
    assert (saved_dir / selected.name).read_bytes() == selected.read_bytes()
    assert (install_dir / 'demo' / '__init__.py').read_text() == 'value = 42\n'


def test_install_wheel_rejects_invalid_input_before_export(built_wheel, wheel_install):
    recipe, arch, export_dir, saved_dir, install_dir = wheel_install
    # Renaming only the filename makes the input disagree with its WHEEL metadata.
    invalid = built_wheel.with_name('demo-1.0-cp313-cp313-win_amd64.whl')
    built_wheel.rename(invalid)
    with pytest.raises(RuntimeError, match=r'(?s)wheel tags failed \(exit \d+\): .*Wheel internal tags'):
        recipe.install_wheel(arch, [str(invalid)])
    assert invalid.is_file()
    assert not export_dir.exists()
    assert list(saved_dir.iterdir()) == []
    assert not install_dir.exists()


def test_install_wheel_already_tagged(make_wheel, wheel_install):
    recipe, arch, export_dir, saved_dir, install_dir = wheel_install
    original = make_wheel(platform='android_21_arm64_v8a')

    recipe.install_wheel(arch, [str(original)])

    # --remove must leave the sole copy intact when the platform is unchanged.
    assert original.is_file()
    with WheelFile(original) as archive:
        assert archive.read('demo-1.0.dist-info/WHEEL').count(
            b'Tag: cp313-cp313-android_21_arm64_v8a') == 1
        for entry in archive.filelist:
            if not entry.is_dir():
                archive.read(entry.filename)
    assert (export_dir / original.name).read_bytes() == original.read_bytes()
    assert (saved_dir / original.name).read_bytes() == original.read_bytes()
    assert (install_dir / 'demo' / '__init__.py').read_text() == 'value = 42\n'


def test_install_wheel_preserves_build_tag(make_wheel, wheel_install):
    recipe, arch, export_dir, saved_dir, install_dir = wheel_install
    original = make_wheel(build_tag='1')
    recipe.install_wheel(arch, [str(original)])

    selected = original.with_name('demo-1.0-1-cp313-cp313-android_21_arm64_v8a.whl')
    assert not original.exists()
    with WheelFile(selected) as archive:
        metadata = archive.read('demo-1.0.dist-info/WHEEL')
        assert b'Build: 1\n' in metadata
        assert b'Tag: cp313-cp313-android_21_arm64_v8a\n' in metadata
        for entry in archive.filelist:
            if not entry.is_dir():
                archive.read(entry.filename)
    assert (export_dir / selected.name).read_bytes() == selected.read_bytes()
    assert (saved_dir / selected.name).read_bytes() == selected.read_bytes()
    assert (install_dir / 'demo' / '__init__.py').is_file()


class TestLibraryRecipe(BaseClassSetupBootstrap, unittest.TestCase):
    def setUp(self):
        """
        Initialize a Context with a Bootstrap and a Distribution to properly
        test an library recipe, to do so we reuse `BaseClassSetupBootstrap`
        """
        super().setUp()
        self.ctx.bootstrap = Bootstrap().get_bootstrap('sdl2', self.ctx)
        self.setUp_distribution_with_bootstrap(self.ctx.bootstrap)

    def test_built_libraries(self):
        """The openssl recipe is a library recipe, so it should have set the
        attribute `built_libraries`, but not the case of `pyopenssl` recipe.
        """
        recipe = Recipe.get_recipe('openssl', self.ctx)
        self.assertTrue(recipe.built_libraries)

        recipe = Recipe.get_recipe('pyopenssl', self.ctx)
        self.assertFalse(recipe.built_libraries)

    @mock.patch('pythonforandroid.recipe.exists')
    def test_should_build(self, mock_exists):
        # avoid trying to find the recipe in a non-existing storage directory
        self.ctx.storage_dir = None

        arch = ArchAarch_64(self.ctx)
        recipe = Recipe.get_recipe('openssl', self.ctx)
        recipe.ctx = self.ctx
        self.assertFalse(recipe.should_build(arch))

        mock_exists.return_value = False
        self.assertTrue(recipe.should_build(arch))

    @mock.patch('pythonforandroid.recipe.Recipe.get_libraries')
    @mock.patch('pythonforandroid.recipe.Recipe.install_libs')
    def test_install_libraries(self, mock_install_libs, mock_get_libraries):
        mock_get_libraries.return_value = {
            '/build_lib/libsample1.so',
            '/build_lib/libsample2.so',
        }
        self.ctx.recipe_build_order = [
            "hostpython3",
            "openssl",
            "python3",
            "sdl2",
            "kivy",
        ]
        arch = ArchAarch_64(self.ctx)
        recipe = Recipe.get_recipe('openssl', self.ctx)
        recipe.install_libraries(arch)
        mock_install_libs.assert_called_once_with(
            arch, *mock_get_libraries.return_value
        )


class TesSTLRecipe(BaseClassSetupBootstrap, unittest.TestCase):
    def setUp(self):
        """
        Initialize a Context with a Bootstrap and a Distribution to properly
        test a recipe which depends on android's STL library, to do so we reuse
        `BaseClassSetupBootstrap`
        """
        super().setUp()
        self.ctx.bootstrap = Bootstrap().get_bootstrap('sdl2', self.ctx)
        self.setUp_distribution_with_bootstrap(self.ctx.bootstrap)
        self.ctx.python_recipe = Recipe.get_recipe('python3', self.ctx)

    @mock.patch('shutil.which')
    @mock.patch('pythonforandroid.build.ensure_dir')
    def test_get_recipe_env_with(
        self, mock_ensure_dir, mock_shutil_which
    ):
        """
        Test that :meth:`~pythonforandroid.recipe.STLRecipe.get_recipe_env`
        returns some expected keys and values.

        .. note:: We don't check all the env variables, only those one specific
                  of :class:`~pythonforandroid.recipe.STLRecipe`, the others
                  should be tested in the proper test.
        """
        expected_compiler = (
            f"/opt/android/android-ndk/toolchains/"
            f"llvm/prebuilt/{self.ctx.ndk.host_tag}/bin/clang"
        )
        mock_shutil_which.return_value = expected_compiler

        arch = ArchAarch_64(self.ctx)
        recipe = Recipe.get_recipe('libgeos', self.ctx)
        assert recipe.need_stl_shared, True
        env = recipe.get_recipe_env(arch)
        #  check that the mocks have been called
        mock_ensure_dir.assert_called()
        mock_shutil_which.assert_called_once_with(
            expected_compiler, path=self.ctx.env['PATH']
        )
        self.assertIsInstance(env, dict)

    @mock.patch('pythonforandroid.recipe.Recipe.install_libs')
    @mock.patch('pythonforandroid.recipe.isfile')
    @mock.patch('pythonforandroid.build.ensure_dir')
    def test_install_stl_lib(
        self, mock_ensure_dir, mock_isfile, mock_install_lib
    ):
        """
        Test that :meth:`~pythonforandroid.recipe.STLRecipe.install_stl_lib`,
        calls the method :meth:`~pythonforandroid.recipe.Recipe.install_libs`
        with the proper arguments: a subclass of
        :class:`~pythonforandroid.archs.Arch` and our stl lib
        (:attr:`~pythonforandroid.recipe.STLRecipe.stl_lib_name`)
        """
        mock_isfile.return_value = False

        arch = ArchAarch_64(self.ctx)
        recipe = Recipe.get_recipe('libgeos', self.ctx)
        recipe.ctx = self.ctx
        assert recipe.need_stl_shared, True
        recipe.install_stl_lib(arch)
        mock_install_lib.assert_called_once_with(
            arch,
            os.path.join(arch.ndk_lib_dir, f"lib{recipe.stl_lib_name}.so"),
        )
        mock_ensure_dir.assert_called()

    @mock.patch('pythonforandroid.recipe.Recipe.install_stl_lib')
    def test_postarch_build(self, mock_install_stl_lib):
        arch = ArchAarch_64(self.ctx)
        recipe = Recipe.get_recipe('libgeos', self.ctx)
        assert recipe.need_stl_shared, True
        recipe.postbuild_arch(arch)
        mock_install_stl_lib.assert_called_once_with(arch)

    def test_recipe_download_headers(self):
        """Download header can be created on the fly using environment variables."""
        recipe = DummyRecipe()
        with mock.patch.dict(os.environ, {f'DOWNLOAD_HEADERS_{recipe.name}': '[["header1","foo"],["header2", "bar"]]'}):
            download_headers = recipe.download_headers
        assert download_headers == [("header1", "foo"), ("header2", "bar")]


def test_pyproject_recipe_extra_build_args_isolated():
    class FirstRecipe(PyProjectRecipe):
        name = 'first'

    class SecondRecipe(MesonRecipe):
        name = 'second'

    class CustomArgsRecipe(PyProjectRecipe):
        name = 'custom'
        extra_build_args = ['--initial']

    first = FirstRecipe()
    second = SecondRecipe()
    custom = CustomArgsRecipe()

    first.extra_build_args += ['--first-only']
    second.ensure_args('--second-only')
    custom.extra_build_args.append('--custom-extra')

    assert PyProjectRecipe.extra_build_args == []
    assert MesonRecipe.extra_build_args == []
    assert FirstRecipe.extra_build_args == []
    assert SecondRecipe.extra_build_args == []
    assert CustomArgsRecipe.extra_build_args == ['--initial']
    assert first.extra_build_args == ['--first-only']
    assert second.extra_build_args == ['--second-only']
    assert custom.extra_build_args == ['--initial', '--custom-extra']


def test_recipe_mutable_class_attrs_isolated():
    class BaseCustomRecipe(Recipe):
        name = 'base_custom'

    class PyCustomRecipe(PythonRecipe):
        name = 'py_custom'

    class CyCustomRecipe(CythonRecipe):
        name = 'cy_custom'

    class MesonCustomRecipe(MesonRecipe):
        name = 'meson_custom'

    base_a = BaseCustomRecipe()
    base_b = BaseCustomRecipe()
    py_a = PyCustomRecipe()
    cy_a = CyCustomRecipe()
    meson_a = MesonCustomRecipe()

    base_a.depends.append('foo')
    base_a.patches.append('foo.patch')
    base_a.built_libraries['libfoo.so'] = '.'
    py_a.setup_extra_args.append('--flag')
    py_a.hostpython_prerequisites.append('wheel')
    cy_a.cython_args.append('-3')
    meson_a.hostpython_prerequisites.append('meson==1.4.0')

    assert Recipe.depends == []
    assert Recipe.patches == []
    assert Recipe.built_libraries == {}
    assert base_b.depends == []
    assert base_b.patches == []
    assert base_b.built_libraries == {}
    assert PythonRecipe.setup_extra_args == []
    assert PythonRecipe.hostpython_prerequisites == ['setuptools']
    assert CythonRecipe.cython_args == []
    assert cy_a.hostpython_prerequisites == ['setuptools']
    assert cy_a.setup_extra_args == []
