import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const NODE_NAME = "BatchPromptRowReader";
const UPLOAD_ROUTE = "/prompt_batch_row_reader/upload";
const RESET_ROUTE = "/prompt_batch_row_reader/reset";

function filePathWidget(node) {
  return node.widgets?.find((widget) => widget.name === "file_path");
}

function addValueToCombo(widget, value) {
  if (!widget?.options) {
    return;
  }

  if (Array.isArray(widget.options.values) && !widget.options.values.includes(value)) {
    widget.options.values.push(value);
    widget.options.values.sort();
  }
}

async function uploadPromptFile(node) {
  const input = document.createElement("input");
  input.type = "file";
  input.accept = ".csv,.json,application/json,text/csv,text/plain";

  input.onchange = async () => {
    const file = input.files?.[0];
    if (!file) {
      return;
    }

    const formData = new FormData();
    formData.append("prompt_file", file);

    const response = await api.fetchApi(UPLOAD_ROUTE, {
      method: "POST",
      body: formData,
    });

    const result = await response.json();
    if (!response.ok) {
      throw new Error(result.error || "Upload failed.");
    }

    const widget = filePathWidget(node);
    if (widget) {
      addValueToCombo(widget, result.name);
      widget.value = result.name;
    }

    app.graph.setDirtyCanvas(true, true);
  };

  input.click();
}

async function resetCounter(node) {
  const widget = filePathWidget(node);
  const filePath = widget?.value;

  if (!filePath) {
    throw new Error("Select a CSV or JSON prompt file first.");
  }

  const response = await api.fetchApi(RESET_ROUTE, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ file_path: filePath }),
  });

  const result = await response.json();
  if (!response.ok) {
    throw new Error(result.error || "Reset failed.");
  }

  app.graph.setDirtyCanvas(true, true);
  return result;
}

app.registerExtension({
  name: "comfyui-prompt-batch-row-reader.upload",
  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData.name !== NODE_NAME) {
      return;
    }

    const originalOnNodeCreated = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function (...args) {
      const result = originalOnNodeCreated?.apply(this, args);

      if (!this.widgets?.some((widget) => widget.name === "upload csv/json")) {
        this.addWidget("button", "upload csv/json", "upload", () => {
          uploadPromptFile(this).catch((error) => {
            console.error(error);
            alert(`Prompt batch upload failed: ${error.message}`);
          });
        });
      }

      if (!this.widgets?.some((widget) => widget.name === "reset counter")) {
        this.addWidget("button", "reset counter", "reset", () => {
          resetCounter(this)
            .then(() => {
              console.info("Batch Prompt Row Reader counter reset.");
            })
            .catch((error) => {
              console.error(error);
              alert(`Prompt batch reset failed: ${error.message}`);
            });
        });
      }

      return result;
    };
  },
});
