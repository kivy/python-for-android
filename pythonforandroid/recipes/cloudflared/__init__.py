from pythonforandroid.recipe import Recipe
from pythonforandroid.logger import info


class CloudflaredRecipe(Recipe):

    version = "1.4.0"
    url = None
    depends = ["pyjnius", "cloudflared-kivy", "libcloudflared"]
    site_packages_name = "cloudflared"

    def build_arch(self, arch):
        super().build_arch(arch)
        info(f"done building cloudflared-{self.version}")


recipe = CloudflaredRecipe()
