#!/usr/bin/env python3
"""
Automates making releases for Godot project.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path


def get_editor():
    """Get default editor command."""
    # Check env var first
    env_editor = os.environ.get('EDITOR')
    if env_editor:
        return env_editor
    
    # Fallback to common editors, check if they exist
    for editor in ['vim', 'nano', 'emacs']:
        if shutil.which(editor):
            return editor
    return 'vim'

def update_project_godot(project_path: Path, version: str) -> bool:
    """Update config/version in project.godot"""
    content = project_path.read_text()
    # Match config/version="1.4.1" pattern
    pattern = r'(config/version=")[^"]*(")'
    replacement = r'\g<1>' + version + r'\g<2>'
    new_content = re.sub(pattern, replacement, content)
    
    if new_content == content:
        print(f"Warning: Could not find config/version in {project_path}")
        return False
    
    project_path.write_text(new_content)
    print(f"Updated project.godot version to {version}")
    return True

def get_current_version_code(presets_path: Path) -> int:
    """Get the current highest version code from Android presets"""
    content = presets_path.read_text()
    # Find all version/code entries for Android presets
    pattern = r'\[preset\.\d+\].*?platform="Android".*?version/code=(\d+)'
    matches = re.findall(pattern, content, flags=re.DOTALL)
    
    if not matches:
        return 0
    
    return max(int(code) for code in matches)

def bump_android_version_code(presets_path: Path) -> int:
    """Bump version/code for all Android presets in export_presets.cfg, return new version code"""
    content = presets_path.read_text()
    
    current_code = get_current_version_code(presets_path)
    new_version_code = current_code + 1
    
    # Find all Android presets and bump version/code
    # Pattern: [preset.X] followed by platform="Android" then version/code=...
    preset_pattern = r'(\[preset\.(\d+)\].*?platform="Android".*?version/code=)(\d+)'
    
    def replace_version_code(match: re.Match[str]) -> str:
        return f"{match.group(1)}{new_version_code}"
    
    new_content = re.sub(preset_pattern, replace_version_code, content, flags=re.DOTALL)
    
    if new_content == content:
        print(f"Warning: Could not find Android presets with version/code in {presets_path}")
        return current_code
    
    presets_path.write_text(new_content)
    print(f"Bumped Android versionCode from {current_code} to {new_version_code} in export_presets.cfg")
    return new_version_code

def update_release_md(release_path: Path, version: str) -> bool:
    """Update first line of RELEASE.md to have correct version"""
    content = release_path.read_text()
    lines = content.splitlines(keepends=True)
    
    if not lines:
        print("Error: RELEASE.md is empty")
        return False
    
    # First line pattern: "Tango.gd | v1.4.1" or similar
    first_line = lines[0]
    # Replace version part
    pattern = r'^(.*\| )v?(\d+\.\d+\.\d+.*)$'
    match = re.match(pattern, first_line.strip())
    
    if match:
        new_first_line = f"{match.group(1)}v{version}\n"
    else:
        # Fallback: just prepend v and replace
        new_first_line = f"Tango.gd | v{version}\n"
    
    lines[0] = new_first_line
    release_path.write_text(''.join(lines))
    print(f"Updated RELEASE.md first line to v{version}")
    return True

def open_editor(filepath: Path) -> bool:
    """Open file in editor"""
    editor = get_editor()
    try:
        subprocess.run([editor, str(filepath)], check=True)
        print(f"Opened {filepath} in {editor}")
        return True
    except subprocess.CalledProcessError as e:
        print(f"Error opening editor: {e}")
        return False

def create_changelog(changelog_text: str, version_code: int, repo_root: Path) -> bool:
    """Create changelog file in fastlane/metadata/android/en-US/changelogs/"""
    if not changelog_text or not changelog_text.strip():
        print("Warning: Changelog is empty, skipping changelog file creation")
        return True
    
    changelog_dir = repo_root / 'fastlane' / 'metadata' / 'android' / 'en-US' / 'changelogs'
    changelog_dir.mkdir(parents=True, exist_ok=True)
    
    changelog_path = changelog_dir / f"{version_code}.txt"
    changelog_path.write_text(changelog_text)
    print(f"Created changelog at {changelog_path}")
    return True

def commit_changes(version: str, version_code: int, repo_root: Path, *, dry: bool) -> bool:
    """Commit changes"""
    try:
        # Add all relevant files including changelog
        changelog_dir = repo_root / 'fastlane' / 'metadata' / 'android' / 'en-US' / 'changelogs'
        files_to_add = ['project.godot', 'export_presets.cfg', 'RELEASE.md']
        
        # Add changelog if it exists
        if changelog_dir.exists():
            changelog_file = changelog_dir / f"{version_code}.txt"
            if changelog_file.exists():
                files_to_add.append(str(changelog_file.relative_to(repo_root)))
        
        if dry:
            print(f"DRY: git add {' '.join(files_to_add)}")
            print(f"DRY: git commit -m 'Release v{version}")
        else:
            subprocess.run(['git', 'add'] + files_to_add, check=True)
            subprocess.run(['git', 'commit', '-m', f'Release v{version}'], check=True)
        print(f"Committed changes as 'Release v{version}'")
        return True
    except subprocess.CalledProcessError as e:
        print(f"Error committing changes: {e}")
        return False

def create_tag(version: str, release_path: Path, *, dry: bool) -> bool:
    """Create annotated tag"""
    tag_name = f"v{version}"
    try:
        if dry:
            print(f"DRY: git tag --annotate --cleanup=whitespace --file {release_path} {tag_name}")
        else:
            subprocess.run([
                'git', 'tag', '--annotate', '--cleanup=whitespace',
                '--file', str(release_path), tag_name
            ], check=True)
        print(f"Created tag {tag_name}")
        return True
    except subprocess.CalledProcessError as e:
        print(f"Error creating tag: {e}")
        return False

def push_tag(*, dry: bool) -> bool:
    """Push tag"""
    try:
        if dry:
            print("DRY: git push")
            print("DRY: git push --tags")
        else:
            subprocess.run(['git', 'push'], check=True)
            subprocess.run(['git', 'push', '--tags'], check=True)
        print("Pushed tag")
        return True
    except subprocess.CalledProcessError as e:
        print(f"Error pushing tag: {e}")
        return False

def confirm(prompt: str) -> bool:
    """Ask user for confirmation"""
    response = input(f"{prompt} [y/N]: ").strip().lower()
    return response in ('y', 'yes')

def main():
    parser = argparse.ArgumentParser(description='Automate Godot project releases')
    parser.add_argument('version', help='Semantic version (e.g., 1.5.0)')
    parser.add_argument('--dry', '-d', help="Dry run, do not commit or tag.", action="store_true")
    args = parser.parse_args()
    
    version = str(args.version)
    dry = bool(args.dry)
    
    # Validate version format
    if not re.match(r'^\d+\.\d+\.\d+$', version):
        print("Error: Version must be in semantic format X.Y.Z")
        sys.exit(1)
    
    repo_root = Path.cwd()
    project_path = repo_root / 'project.godot'
    presets_path = repo_root / 'export_presets.cfg'
    release_path = repo_root / 'RELEASE.md'
    
    print(f"Starting release process for v{version}")
    print("=" * 50)
    
    # Update project.godot
    if not update_project_godot(project_path, version):
        sys.exit(1)
    
    # Bump Android versionCode (incremental)
    version_code = bump_android_version_code(presets_path)
    if version_code == 0:
        sys.exit(1)
    
    # Update RELEASE.md first line
    if not update_release_md(release_path, version):
        sys.exit(1)
    
    # Open RELEASE.md for user editing
    print("\nOpening RELEASE.md for you to update...")
    open_editor(release_path)
    
    # Read updated RELEASE.md to get final changelog
    content = release_path.read_text()
    lines = content.splitlines(keepends=True)
    final_changelog = ''.join(lines[1:]) if len(lines) > 1 else ""
    
    # Create changelog file
    if not create_changelog(final_changelog, version_code, repo_root):
        sys.exit(1)
    
    # Commit changes
    if not commit_changes(version, version_code, repo_root, dry=dry):
        sys.exit(1)
    
    # Ask if prepared for release
    print("\n" + "=" * 50)
    if not confirm("Are you prepared for release?"):
        print("Release cancelled. Tag not created.")
        print("You can review changes and run again.")
        sys.exit(0)
    
    # Create tag
    if not create_tag(version, release_path, dry=dry):
        sys.exit(1)
    
    # Push tag
    if not push_tag(dry=dry):
        sys.exit(1)
    
    print("\n" + "=" * 50)
    print(f"Release v{version} (version code {version_code}) completed successfully!")

if __name__ == '__main__':
    main()
