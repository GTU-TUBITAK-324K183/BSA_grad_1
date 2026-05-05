import os

def patch_file(path, target, replacement):
    try:
        with open(path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        if target in content:
            new_content = content.replace(target, replacement)
            with open(path, 'w', encoding='utf-8') as f:
                f.write(new_content)
            print(f"Successfully patched {path}")
        else:
            print(f"Target string not found in {path}")
            # Check if already patched
            if replacement in content:
                 print(f"File {path} already patched")
            else:
                 print(f"Could not find target to patch in {path}")

    except Exception as e:
        print(f"Error patching {path}: {e}")

# Patch 1: modelscope syntax error
ddpm_path = r"C:\Users\GTU_DOVE\Documents\BSA\mineru_work\venv\Lib\site-packages\modelscope\models\cv\anydoor\ldm\models\diffusion\ddpm.py"
ddpm_target = "tmp = self.betas**2 (tmp * (1 - self.alphas_cumprod))"
ddpm_replacement = "tmp = self.betas**2 * (tmp * (1 - self.alphas_cumprod))"
patch_file(ddpm_path, ddpm_target, ddpm_replacement)

# Patch 2: doclayout_yolo torch.load
tasks_path = r"C:\Users\GTU_DOVE\Documents\BSA\mineru_work\venv\Lib\site-packages\doclayout_yolo\nn\tasks.py"
tasks_target = 'ckpt = torch.load(file, map_location="cpu")'
tasks_replacement = 'ckpt = torch.load(file, map_location="cpu", weights_only=False)'
patch_file(tasks_path, tasks_target, tasks_replacement)
