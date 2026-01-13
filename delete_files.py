"""
Script to list and delete uploaded files from BytePlus/Ark to free up storage quota.
Use this when you hit the FileQuotaExceeded error.
"""
from ark_utils import get_client

def list_files():
    """List all uploaded files."""
    client = get_client()
    try:
        files = client.files.list()
        file_list = list(files)
        print(f"Found {len(file_list)} files:\n")
        for f in file_list:
            print(f"  ID: {f.id}")
            print(f"  Filename: {f.filename}")
            print(f"  Size: {f.bytes} bytes")
            print(f"  Created: {f.created_at}")
            print(f"  Status: {f.status}")
            print("-" * 40)
        return file_list
    except Exception as e:
        print(f"Error listing files: {e}")
        return []

def delete_file(file_id):
    """Delete a single file by ID."""
    client = get_client()
    try:
        result = client.files.delete(file_id)
        print(f"Deleted file: {file_id}")
        return result
    except Exception as e:
        print(f"Error deleting file {file_id}: {e}")
        return None

def delete_all_files():
    """Delete all uploaded files."""
    files = list_files()
    if not files:
        print("No files to delete.")
        return

    print(f"\nDeleting {len(files)} files...")
    deleted = 0
    for f in files:
        if delete_file(f.id):
            deleted += 1

    print(f"\nDeleted {deleted}/{len(files)} files.")

if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        if sys.argv[1] == "list":
            list_files()
        elif sys.argv[1] == "delete-all":
            confirm = input("Are you sure you want to delete ALL files? (yes/no): ")
            if confirm.lower() == "yes":
                delete_all_files()
            else:
                print("Cancelled.")
        elif sys.argv[1] == "delete":
            if len(sys.argv) > 2:
                delete_file(sys.argv[2])
            else:
                print("Usage: python delete_files.py delete <file_id>")
        else:
            print("Unknown command. Use: list, delete <file_id>, or delete-all")
    else:
        print("Usage:")
        print("  python delete_files.py list          - List all files")
        print("  python delete_files.py delete <id>   - Delete a specific file")
        print("  python delete_files.py delete-all    - Delete all files")
