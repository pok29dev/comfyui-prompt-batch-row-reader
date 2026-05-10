import csv
import hashlib
import json
import os
import re
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

try:
    import folder_paths
except ImportError:
    folder_paths = None


IMAGE_NAME_KEYS = ("image_name", "name", "filename")
PROMPT_KEYS = ("prompt", "positive", "text")
JSON_ROW_LIST_KEYS = ("prompts", "prompts_set", "prompt_set", "rows", "data", "items")
STATE_SUFFIX = ".state.json"
LOCK_SUFFIX = ".state.lock"
MAX_FILENAME_LENGTH = 120
SUPPORTED_PROMPT_EXTENSIONS = {".csv", ".json"}


def _input_directory():
    if folder_paths is None:
        return Path.cwd()
    return Path(folder_paths.get_input_directory())


def _normalize_relative_path(path):
    return str(path).replace("\\", "/")


def list_prompt_files():
    input_dir = _input_directory()
    if not input_dir.exists():
        return ["batch_prompts.csv"]

    files = []
    for file_path in input_dir.rglob("*"):
        if file_path.is_file() and file_path.suffix.lower() in SUPPORTED_PROMPT_EXTENSIONS:
            files.append(_normalize_relative_path(file_path.relative_to(input_dir)))

    return sorted(files) or ["batch_prompts.csv"]


def sanitize_filename(value, fallback="image_0000"):
    text = "" if value is None else str(value).strip()
    if not text:
        text = fallback

    text = re.sub(r'[\\/:*?"<>|]+', "_", text)
    text = re.sub(r"\s+", "_", text)
    text = re.sub(r"_+", "_", text).strip("._ ")

    if not text:
        text = fallback

    if len(text) > MAX_FILENAME_LENGTH:
        text = text[:MAX_FILENAME_LENGTH].rstrip("._ ")

    return text or fallback


def resolve_input_path(file_path):
    if not file_path or not str(file_path).strip():
        raise ValueError("file_path is required.")

    raw_path = Path(str(file_path).strip()).expanduser()
    if raw_path.is_absolute():
        resolved_path = raw_path
    else:
        resolved_path = _input_directory() / raw_path

    resolved_path = resolved_path.resolve()
    if not resolved_path.exists():
        raise FileNotFoundError(
            f"Batch Prompt Row Reader could not find prompt file: {resolved_path}"
        )
    if not resolved_path.is_file():
        raise ValueError(f"Prompt path is not a file: {resolved_path}")

    return resolved_path


def file_hash(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _first_present_value(row, keys):
    for key in keys:
        value = row.get(key)
        if value is not None and str(value).strip():
            return value
    return None


def _normalize_row(row, row_index):
    if not isinstance(row, dict):
        raise ValueError(f"Row {row_index} must be an object/dictionary.")

    prompt = _first_present_value(row, PROMPT_KEYS)
    if prompt is None:
        raise ValueError(
            f"Row {row_index} is missing a prompt. Expected one of: "
            f"{', '.join(PROMPT_KEYS)}"
        )

    fallback_name = f"image_{row_index:04d}"
    image_name = sanitize_filename(_first_present_value(row, IMAGE_NAME_KEYS), fallback_name)

    return {
        "image_name": image_name,
        "prompt": str(prompt),
    }


def _looks_like_prompt_row(row):
    if not isinstance(row, dict):
        return False
    return _first_present_value(row, PROMPT_KEYS) is not None


def _extract_json_rows(data):
    if isinstance(data, list):
        return data

    if not isinstance(data, dict):
        raise ValueError("JSON prompt file must contain an object or an array.")

    if _looks_like_prompt_row(data):
        return [data]

    for key in JSON_ROW_LIST_KEYS:
        value = data.get(key)
        if isinstance(value, list):
            return value

    for key, value in data.items():
        if isinstance(value, list) and any(_looks_like_prompt_row(item) for item in value):
            return value

    raise ValueError(
        "JSON prompt file must be an array, a single prompt object, or an object "
        f"with a prompt row array such as: {', '.join(JSON_ROW_LIST_KEYS)}."
    )


def read_csv_rows(path):
    with open(path, "r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError(f"CSV file has no header row: {path}")

        rows = [_normalize_row(row, index) for index, row in enumerate(reader)]

    if not rows:
        raise ValueError(f"CSV file contains no prompt rows: {path}")

    return rows


def read_json_rows(path):
    with open(path, "r", encoding="utf-8-sig") as handle:
        data = json.load(handle)

    raw_rows = _extract_json_rows(data)
    rows = [_normalize_row(row, index) for index, row in enumerate(raw_rows)]
    if not rows:
        raise ValueError(f"JSON file contains no prompt rows: {path}")

    return rows


def read_rows(path, file_type):
    normalized_type = str(file_type).lower().strip()
    if normalized_type == "csv":
        return read_csv_rows(path)
    if normalized_type == "json":
        return read_json_rows(path)
    raise ValueError(f"Unsupported file_type '{file_type}'. Expected 'csv' or 'json'.")


def _state_path_for(prompt_path):
    return Path(f"{prompt_path}{STATE_SUFFIX}")


def _lock_path_for(prompt_path):
    return Path(f"{prompt_path}{LOCK_SUFFIX}")


def load_state(state_path):
    if not Path(state_path).exists():
        return {"current_index": 0}

    try:
        with open(state_path, "r", encoding="utf-8") as handle:
            state = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"State file is not valid JSON: {state_path}") from exc

    if not isinstance(state, dict):
        raise ValueError(f"State file must contain a JSON object: {state_path}")

    try:
        current_index = int(state.get("current_index", 0))
    except (TypeError, ValueError):
        current_index = 0

    state["current_index"] = max(0, current_index)
    return state


def save_state_atomic(state_path, state):
    state_path = Path(state_path)
    state_path.parent.mkdir(parents=True, exist_ok=True)

    fd, temp_path = tempfile.mkstemp(
        prefix=f".{state_path.name}.",
        suffix=".tmp",
        dir=state_path.parent,
        text=True,
    )

    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(state, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, state_path)
    finally:
        if os.path.exists(temp_path):
            os.unlink(temp_path)


def reset_state_for_file(prompt_path):
    state_path = _state_path_for(prompt_path)
    lock_path = _lock_path_for(prompt_path)

    with _state_lock(lock_path):
        state = {
            "current_index": 0,
            "last_output_index": None,
            "file_path": str(prompt_path),
            "file_hash": file_hash(prompt_path),
            "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        save_state_atomic(state_path, state)

    return state_path


@contextmanager
def _state_lock(lock_path, timeout_seconds=10.0, poll_seconds=0.05):
    lock_path = Path(lock_path)
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    fd = None

    # This lightweight lock protects the local read/update/write cycle. Very
    # large parallel queues or network filesystems may need stronger locking.
    while fd is None:
        try:
            fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode("utf-8"))
        except FileExistsError:
            if time.monotonic() - start > timeout_seconds:
                raise TimeoutError(f"Timed out waiting for state lock: {lock_path}")
            time.sleep(poll_seconds)

    try:
        yield
    finally:
        if fd is not None:
            os.close(fd)
        try:
            os.unlink(lock_path)
        except FileNotFoundError:
            pass


def _select_index(requested_index, total_rows, loop_when_end):
    if total_rows <= 0:
        raise ValueError("Prompt file contains no rows.")

    if requested_index >= total_rows:
        if loop_when_end:
            return requested_index % total_rows, False
        return total_rows - 1, True

    return requested_index, False


class BatchPromptRowReader:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "file_path": (list_prompt_files(), {"default": "batch_prompts.csv", "file_upload": True}),
                "file_type": (["csv", "json"], {"default": "csv"}),
                "mode": (["next_row", "index_row"], {"default": "next_row"}),
                "index": ("INT", {"default": 0, "min": 0, "max": 999999}),
                "loop_when_end": ("BOOLEAN", {"default": False}),
            }
        }

    RETURN_TYPES = ("STRING", "STRING", "INT", "INT", "BOOLEAN")
    RETURN_NAMES = ("image_name", "prompt", "current_index", "total_rows", "is_end")
    FUNCTION = "read_row"
    CATEGORY = "batch/prompt"

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        return float("nan")

    def read_row(self, file_path, file_type, mode, index, loop_when_end, reset_counter=False):
        prompt_path = resolve_input_path(file_path)
        rows = read_rows(prompt_path, file_type)
        total_rows = len(rows)
        state_path = _state_path_for(prompt_path)

        if mode == "index_row":
            selected_index, is_end = _select_index(int(index), total_rows, loop_when_end)
            row = rows[selected_index]
            return (
                row["image_name"],
                row["prompt"],
                selected_index,
                total_rows,
                is_end,
            )

        if mode != "next_row":
            raise ValueError(f"Unsupported mode '{mode}'. Expected 'next_row' or 'index_row'.")

        lock_path = _lock_path_for(prompt_path)
        with _state_lock(lock_path):
            state = load_state(state_path)

            requested_index = int(state.get("current_index", 0))
            selected_index, is_end = _select_index(requested_index, total_rows, loop_when_end)
            row = rows[selected_index]

            state.update(
                {
                    "current_index": requested_index + 1,
                    "last_output_index": selected_index,
                    "total_rows": total_rows,
                    "file_path": str(prompt_path),
                    "file_hash": file_hash(prompt_path),
                    "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                }
            )
            save_state_atomic(state_path, state)

        return (
            row["image_name"],
            row["prompt"],
            selected_index,
            total_rows,
            is_end,
        )
