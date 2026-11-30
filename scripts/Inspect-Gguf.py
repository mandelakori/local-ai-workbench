"""Read model identity and FIM metadata without loading model tensors."""

import argparse
import json
from pathlib import Path
import struct


FORMATS = {0: 'B', 1: 'b', 2: 'H', 3: 'h', 4: 'I', 5: 'i', 6: 'f', 7: '?',
           10: 'Q', 11: 'q', 12: 'd'}


def number(stream, fmt):
    return struct.unpack('<' + fmt, stream.read(struct.calcsize('<' + fmt)))[0]


def value(stream, kind, keep=False):
    if kind in FORMATS:
        fmt = FORMATS[kind]
        if keep:
            return number(stream, fmt)
        stream.seek(struct.calcsize('<' + fmt), 1)
    elif kind == 8:
        count = number(stream, 'Q')
        if keep:
            return stream.read(count).decode('utf-8', errors='replace')
        stream.seek(count, 1)
    elif kind == 9:
        subtype, length = number(stream, 'I'), number(stream, 'Q')
        if subtype in FORMATS and not keep:
            stream.seek(struct.calcsize('<' + FORMATS[subtype]) * length, 1)
        else:
            for _ in range(length):
                value(stream, subtype)
    else:
        raise ValueError(f'Unsupported GGUF type {kind}')
    return None


def inspect(path):
    with path.open('rb') as stream:
        if stream.read(4) != b'GGUF':
            raise ValueError(f'Expected GGUF magic in {path}')
        version = number(stream, 'I')
        if version not in (2, 3):
            raise ValueError(f'Unsupported GGUF version {version}')
        tensors, fields = number(stream, 'Q'), number(stream, 'Q')
        metadata = {}
        for _ in range(fields):
            key = value(stream, 8, keep=True)
            kind = number(stream, 'I')
            retain = (key in ('general.name', 'general.architecture', 'general.finetune', 'general.file_type',
                              'general.size_label', 'general.basename', 'general.quantization_version', 'clip.projector_type')
                      or key.startswith(('general.base_model.', 'tokenizer.ggml.fim_')))
            data = value(stream, kind, keep=retain)
            if retain:
                metadata[key] = data
    return {'path': str(path), 'file_bytes': path.stat().st_size, 'gguf_version': version,
            'tensors': tensors, 'metadata': metadata}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    print(json.dumps([inspect(path) for path in sorted(args.directory.rglob('*.gguf'))], indent=2))


if __name__ == '__main__':
    main()
