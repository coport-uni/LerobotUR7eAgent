"""Load SAM3 once on the GPU and report time and memory.

Run inside the SAM3 environment on the GPU container. It downloads the
gated checkpoint on first use (needs Hugging Face access to
facebook/sam3) and checks that the model fits and runs before the HTTP
server is started.
"""

import time

import numpy as np
import torch
from PIL import Image
from sam3.model.sam3_image_processor import Sam3Processor
from sam3.model_builder import build_sam3_image_model

bytes_per_gib = 1024**3
probe_size = (640, 480)
probe_prompt = "cube"


def main() -> None:
    """Build the model, run one blank-image prompt, print the numbers."""
    print("torch", torch.__version__, "cuda", torch.version.cuda)
    print("device", torch.cuda.get_device_name(0))
    torch.backends.cuda.matmul.allow_tf32 = True
    torch.backends.cudnn.allow_tf32 = True

    start = time.time()
    model = build_sam3_image_model(enable_inst_interactivity=True)
    model = model.to("cuda")
    processor = Sam3Processor(model, device="cuda", confidence_threshold=0.0)
    load_s = time.time() - start
    loaded_gib = torch.cuda.memory_allocated() / bytes_per_gib
    print(f"load {load_s:.1f} s, allocated {loaded_gib:.2f} GiB")

    image = Image.fromarray(np.zeros((*probe_size[::-1], 3), dtype=np.uint8))
    for attempt in range(2):
        start = time.time()
        with torch.autocast("cuda", dtype=torch.bfloat16):
            state = processor.set_image(image)
            output = processor.set_text_prompt(state=state, prompt=probe_prompt)
        torch.cuda.synchronize()
        masks = output.get("masks")
        count = 0 if masks is None else len(masks)
        print(
            f"probe {attempt}: {time.time() - start:.2f} s, "
            f"{count} masks on a blank image"
        )
    peak_gib = torch.cuda.max_memory_allocated() / bytes_per_gib
    print(f"peak allocated {peak_gib:.2f} GiB")


if __name__ == "__main__":
    main()
