import os
import sys
import asyncio
from loguru import logger
from mineru.cli.client import main as mineru_main

async def main(input_dir=None, output_dir=None, max_workers=4):
    """
    Processing logic using native Mineru CLI imported as library.
    """
    # 1. Configure Loguru to sink to sys.stderr (which we capture in GUI)
    logger.remove()
    logger.add(sys.stderr, format="{time} {level} {message}", level="INFO")

    input_dir = os.path.abspath(input_dir) if input_dir else os.path.abspath("./input_pdfs")
    output_dir = os.path.abspath(output_dir) if output_dir else os.path.abspath("./output_parsed")
    
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
        
    print(f"🚀 Starting Mineru Processing (Internal Mode)...")
    print(f"📂 Input: {input_dir}")
    print(f"📂 Output: {output_dir}")
    
    # 2. Check input files explicitly
    if os.path.exists(input_dir):
        files = os.listdir(input_dir)
        print(f"📄 Found {len(files)} files in input directory:")
        for f in files:
            print(f"  - {f}")
    else:
        print(f"❌ Input directory does not exist: {input_dir}")
        return

    # 3. Construct args
    cmd_args = [
        "-p", input_dir,
        "-o", output_dir,
        "--method", "auto",
        "--device", "cpu" # Safer for packaging
    ]
    
    print(f"🔧 Invoking internal mineru with args: {cmd_args}")
    
    try:
        # We invoke the Click command object directly.
        # standalone_mode=False is CRITICAL.
        mineru_main.main(args=cmd_args, standalone_mode=False)
        
        print("✅ Mineru Batch Processing Complete!")
            
    except SystemExit as e:
        if e.code != 0:
            print(f"❌ Mineru exited with code: {e.code}")
    except Exception as e:
        print(f"❌ Processing Error: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(main())
