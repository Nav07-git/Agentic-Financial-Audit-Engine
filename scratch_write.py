
import pathlib, textwrap

# ---- extraction.py ----
extraction = textwrap.dedent(open('code/ai/_extraction_content.txt').read())
pathlib.Path('code/ai/extraction.py').write_text(extraction, encoding='utf-8')
print('Done')
