
import argostranslate.package

print("Updating Argos package list...")

argostranslate.package.update_package_index()

packages = argostranslate.package.get_available_packages()

for source, target in [("ja", "en"), ("en", "ja")]:
    package = next(
        (
            item for item in packages
            if item.from_code == source
            and item.to_code == target
        ),
        None
    )

    if package is None:
        print(f"Package not found: {source} -> {target}")
        continue

    print(f"Downloading {source} -> {target}...")

    print("Download link:", package.links[0])
    input("Press Enter to exit...")

    print(f"Installing {source} -> {target}...")

    argostranslate.package.install_from_path(download_path)

print("Translation package installation completed!")
