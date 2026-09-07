import json
import logging
import os
import sys


def extract(path, limits):
    if os.name != 'nt':
        import resource
        memory = limits['memory_mb'] * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
        resource.setrlimit(resource.RLIMIT_CPU, (limits['seconds'], limits['seconds'] + 1))
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    logging.disable(logging.CRITICAL)
    try:
        reader = PdfReader(path)
        if reader.is_encrypted:
            return {'error': 'encrypted'}
        if len(reader.pages) > limits['pages']:
            return {'error': 'page_limit'}
        parts = []
        total = 0
        for page in reader.pages:
            text = page.extract_text() or ''
            total += len(text)
            if total > limits['characters']:
                return {'error': 'text_limit'}
            parts.append(text)
        text = '\n'.join(parts).replace('\x00', '').strip()
        return {'text': text} if text else {'error': 'no_text'}
    except MemoryError:
        return {'error': 'memory_limit'}
    except PdfReadError:
        return {'error': 'invalid_pdf'}
    except FileNotFoundError:
        return {'error': 'file_missing'}
    except Exception:
        return {'error': 'invalid_pdf'}


if __name__ == '__main__':
    try:
        result = extract(sys.argv[1], json.loads(sys.argv[2]))
    except Exception:
        result = {'error': 'system_error'}
    sys.stdout.buffer.write(json.dumps(result, ensure_ascii=True).encode('utf-8'))
