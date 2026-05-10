# ComfyUI Prompt Batch Row Reader

Version: `0.3.0`

A small ComfyUI custom node pack that reads a CSV or JSON prompt batch file and outputs one row per queue execution.

Use ComfyUI's own **Queue Prompt** batch count to repeat the workflow. This node does not enqueue child workflows.

## Installation

1. Place this folder in your ComfyUI custom nodes directory:

   ```text
   ComfyUI/custom_nodes/comfyui-prompt-batch-row-reader
   ```

2. Restart ComfyUI.
3. Refresh your browser page so ComfyUI loads the custom upload button JavaScript.
4. Add the node named **Batch Prompt Row Reader** from category `batch/prompt`.

## Inputs and Outputs

Inputs:

- `file_path`: CSV or JSON file selector from the ComfyUI input directory. Use the `upload csv/json` button on the node to add a file to `ComfyUI/input/`, then the node selects it automatically.
- `file_type`: `csv` or `json`.
- `mode`: `next_row` or `index_row`.
- `index`: row index used by `index_row` mode.
- `loop_when_end`: wrap back to the first row when the counter reaches the end.

Buttons:

- `upload csv/json`: upload a `.csv` or `.json` prompt file into `ComfyUI/input/`.
- `reset counter`: reset the selected file's saved row counter to `0` immediately.

Outputs:

- `image_name`
- `prompt`
- `current_index`
- `total_rows`
- `is_end`

## CSV Format

Copy `examples/batch_prompts.csv` into your ComfyUI input directory, or create a file like:

```csv
image_name,prompt
cat_001,"cute cat sitting on wooden table"
dog_001,"golden retriever running in a park"
city_001,"cyberpunk city at night, neon lights"
```

Image name columns can be `image_name`, `name`, or `filename`.

Prompt columns can be `prompt`, `positive`, or `text`.

## JSON Format

JSON array:

```json
[
  {
    "image_name": "cat_001",
    "prompt": "cute cat sitting on wooden table"
  },
  {
    "image_name": "dog_001",
    "prompt": "golden retriever running in a park"
  }
]
```

JSON object:

```json
{
  "prompts": [
    {
      "image_name": "cat_001",
      "prompt": "cute cat sitting on wooden table"
    }
  ]
}
```

Other JSON object wrappers are also supported when they contain prompt rows with `image_name` and `prompt`, including:

```json
{
  "project_name": "Warm Minimal Boudoir",
  "total_prompts": 10,
  "prompts_set": [
    {
      "image_name": "Brown Silk Recline",
      "prompt": "example prompt text"
    }
  ]
}
```

Supported top-level row array keys include `prompts`, `prompts_set`, `prompt_set`, `rows`, `data`, and `items`. A single JSON object with `image_name` and `prompt` is also accepted.

## Queue Prompt Batch Count

To process multiple rows:

1. Put the prompt file in your ComfyUI input directory, for example `ComfyUI/input/batch_prompts.csv`, or click `upload csv/json` on the node to upload one.
2. Select `batch_prompts.csv` in `file_path`.
3. Set `file_type` to `csv`.
4. Set `mode` to `next_row`.
5. Press **Queue Prompt** with batch count `3`.

Expected result:

- First queued run uses row `0`.
- Second queued run uses row `1`.
- Third queued run uses row `2`.

Example workflow connections:

```text
Batch Prompt Row Reader prompt -> CLIP Text Encode text
Batch Prompt Row Reader image_name -> Save Image filename_prefix
```

Some ComfyUI versions do not expose the default Save Image `filename_prefix` as a connectable `STRING` input. If yours does not, use a save-image custom node that accepts a string filename, or create a second custom **Save Image With Name** node later.

## Modes

### next_row

Reads the current counter from a sidecar state file, outputs that row, increments the counter, and saves it back.

For `batch_prompts.csv`, the sidecar state file is:

```text
batch_prompts.csv.state.json
```

### index_row

Ignores the stored counter and outputs the row specified by `index`.

This mode does not update the state file.

## End of File

If `loop_when_end` is disabled and the current index is greater than or equal to the number of rows, the node returns the last row and sets `is_end = true`.

If `loop_when_end` is enabled, the node wraps with `current_index % total_rows`.

## Reset Counter

Click `reset counter` on the node to reset the selected file's saved counter to `0`.

Reset is a button action, not a workflow input. You do not need to queue or run the workflow to reset the counter.

## Cache Behavior

The node implements `IS_CHANGED` and returns `float("nan")` so ComfyUI re-executes it on every queued run.

This is required because the node reads external files and an external counter state file. Without this, ComfyUI may reuse cached output and repeat the same prompt.

## Troubleshooting

### Same prompt repeated

- Confirm the node has `mode = next_row`.
- Do not click `reset counter` between queued runs unless you want to start again at row `0`.
- Restart ComfyUI if an old version of the node was loaded.

### File not found

- The `file_path` dropdown lists `.csv` and `.json` files from the ComfyUI input directory.
- Click `upload csv/json` on the node to upload a prompt file into `ComfyUI/input/`.
- If the upload button is missing, restart ComfyUI and refresh the browser page so the `web/` extension is loaded.
- If a newly uploaded file does not appear, refresh the browser page or restart ComfyUI.

### Prompt missing

Each row needs one of these prompt keys:

```text
prompt, positive, text
```

### Filename not connected

Connect `image_name` to a save node that accepts a string filename or filename prefix. If the default Save Image node does not expose a connectable filename input, use a compatible custom save node.

### Queue reached end of file

If `is_end` is true, the counter has reached the end of the file.

- Enable `loop_when_end` to wrap around.
- Disable `loop_when_end` to keep returning the last row while signaling `is_end = true`.
- Click `reset counter` when you want to start from row `0` again.
