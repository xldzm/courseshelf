from pathlib import Path


FILE_TYPES = {
    '.md': ('markdown', 'text/markdown', 'markdown'),
    '.markdown': ('markdown', 'text/markdown', 'markdown'),
    '.txt': ('text', 'text/plain', 'plaintext'),
    '.text': ('text', 'text/plain', 'plaintext'),
    '.log': ('text', 'text/plain', 'plaintext'),
    '.json': ('text', 'application/json', 'json'),
    '.yaml': ('text', 'application/yaml', 'yaml'),
    '.yml': ('text', 'application/yaml', 'yaml'),
    '.toml': ('text', 'application/toml', 'toml'),
    '.ini': ('text', 'text/plain', 'ini'),
    '.csv': ('text', 'text/csv', 'csv'),
    '.tsv': ('text', 'text/tab-separated-values', 'csv'),
    '.xml': ('text', 'application/xml', 'xml'),
    '.html': ('text', 'text/html', 'html'),
    '.css': ('text', 'text/css', 'css'),
    '.scss': ('text', 'text/x-scss', 'css'),
    '.js': ('text', 'text/javascript', 'javascript'),
    '.jsx': ('text', 'text/javascript', 'jsx'),
    '.ts': ('text', 'text/typescript', 'typescript'),
    '.tsx': ('text', 'text/typescript', 'tsx'),
    '.py': ('text', 'text/x-python', 'python'),
    '.java': ('text', 'text/x-java-source', 'java'),
    '.c': ('text', 'text/x-c', 'c'),
    '.h': ('text', 'text/x-c', 'c'),
    '.cpp': ('text', 'text/x-c++src', 'cpp'),
    '.hpp': ('text', 'text/x-c++src', 'cpp'),
    '.cs': ('text', 'text/x-csharp', 'csharp'),
    '.go': ('text', 'text/x-go', 'go'),
    '.rs': ('text', 'text/x-rust', 'rust'),
    '.rb': ('text', 'text/x-ruby', 'ruby'),
    '.php': ('text', 'text/x-php', 'php'),
    '.swift': ('text', 'text/x-swift', 'swift'),
    '.kt': ('text', 'text/x-kotlin', 'kotlin'),
    '.sql': ('text', 'application/sql', 'sql'),
    '.sh': ('text', 'application/x-sh', 'shell'),
    '.bat': ('text', 'application/x-bat', 'batch'),
    '.ps1': ('text', 'text/plain', 'powershell'),
}


def classify_filename(filename):
    suffix = Path(filename).suffix.lower()
    if suffix == '.pdf':
        return 'pdf', 'application/pdf', 'pdf', suffix
    try:
        file_kind, media_type, syntax_language = FILE_TYPES[suffix]
    except KeyError as error:
        raise ValueError('Unsupported file extension.') from error
    return file_kind, media_type, syntax_language, suffix


def public_file_types():
    return [
        {'extension': extension, 'file_kind': kind, 'mime_type': mime, 'syntax_language': language}
        for extension, (kind, mime, language) in sorted(FILE_TYPES.items())
    ] + [{'extension': '.pdf', 'file_kind': 'pdf', 'mime_type': 'application/pdf', 'syntax_language': 'pdf'}]
