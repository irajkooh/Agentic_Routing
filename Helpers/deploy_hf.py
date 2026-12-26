"""Deploy only tracked source to a pre-created HF Space. Never uploads .env or venv."""
import os
import subprocess
import tempfile
from pathlib import Path
import shutil
from huggingface_hub import HfApi
from huggingface_hub.utils import HfHubHTTPError

def main():
    token=os.environ["HF_TOKEN"]
    owner=os.environ["HF_USERNAME"]
    root=Path(__file__).resolve().parents[1]
    files=subprocess.check_output(["git","ls-files","-z"],cwd=root).decode().split("\0")
    with tempfile.TemporaryDirectory() as d:
        stage=Path(d)
        for name in files:
            if not name or name.startswith((".github/",".venv/")) or name in (".env",):
                continue
            if Path(name).name.startswith(".env") and Path(name).name!=".env.example":
                continue
            source=root/name
            if not source.is_file() or source.is_symlink():
                continue
            target=stage/name
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(source,target)
        api=HfApi(token=token)
        repo_id=f"{owner}/Agentic_Routing"
        api.upload_folder(repo_id=repo_id,repo_type="space",
                          folder_path=stage,commit_message="Deploy tested Agentic_Routing source",
                          delete_patterns=["Outputs/**"])
        try:
            api.restart_space(repo_id=repo_id)
        except HfHubHTTPError as exc:
            if "cpu-basic quota limit" not in str(exc).casefold():
                raise
            print(
                "Source uploaded successfully, but Hugging Face could not restart the Space: "
                "the account has reached its CPU Basic quota. Pause another CPU Basic Space "
                "or upgrade the plan, then restart Agentic_Routing from Hugging Face."
            )
if __name__=="__main__":
    main()
