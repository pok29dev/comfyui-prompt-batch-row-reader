import os
from pathlib import Path

from .batch_prompt_row_reader import (
    BatchPromptRowReader,
    SUPPORTED_PROMPT_EXTENSIONS,
    reset_state_for_file,
    resolve_input_path,
    sanitize_filename,
)


__version__ = "0.3.0"
WEB_DIRECTORY = "./web"


NODE_CLASS_MAPPINGS = {
    "BatchPromptRowReader": BatchPromptRowReader,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "BatchPromptRowReader": "Batch Prompt Row Reader",
}


def _unique_input_filename(input_dir, filename):
    path = input_dir / filename
    if not path.exists():
        return filename

    stem = path.stem
    suffix = path.suffix
    counter = 1
    while True:
        candidate = f"{stem}_{counter:03d}{suffix}"
        if not (input_dir / candidate).exists():
            return candidate
        counter += 1


try:
    import folder_paths
    from aiohttp import web
    from server import PromptServer

    @PromptServer.instance.routes.post("/prompt_batch_row_reader/upload")
    async def upload_prompt_batch_file(request):
        reader = await request.multipart()
        field = await reader.next()

        if field is None or field.name != "prompt_file":
            return web.json_response({"error": "Missing prompt_file upload field."}, status=400)

        original_name = Path(field.filename or "").name
        suffix = Path(original_name).suffix.lower()
        if suffix not in SUPPORTED_PROMPT_EXTENSIONS:
            return web.json_response(
                {"error": "Only .csv and .json prompt batch files are supported."},
                status=400,
            )

        input_dir = Path(folder_paths.get_input_directory())
        input_dir.mkdir(parents=True, exist_ok=True)

        safe_stem = sanitize_filename(Path(original_name).stem, "batch_prompts")
        safe_name = _unique_input_filename(input_dir, f"{safe_stem}{suffix}")
        output_path = input_dir / safe_name

        with open(output_path, "wb") as handle:
            while True:
                chunk = await field.read_chunk()
                if not chunk:
                    break
                handle.write(chunk)

        return web.json_response({"name": safe_name})

    @PromptServer.instance.routes.post("/prompt_batch_row_reader/reset")
    async def reset_prompt_batch_counter(request):
        try:
            data = await request.json()
            file_path = data.get("file_path")
            prompt_path = resolve_input_path(file_path)
            state_path = reset_state_for_file(prompt_path)
        except Exception as exc:
            return web.json_response({"error": str(exc)}, status=400)

        return web.json_response(
            {
                "file_path": str(prompt_path),
                "state_path": str(state_path),
                "current_index": 0,
            }
        )
except Exception:
    pass


__all__ = [
    "BatchPromptRowReader",
    "NODE_CLASS_MAPPINGS",
    "NODE_DISPLAY_NAME_MAPPINGS",
    "WEB_DIRECTORY",
    "__version__",
]
