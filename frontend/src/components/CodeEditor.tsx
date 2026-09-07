import { useEffect, useRef } from 'react';
import { EditorState } from '@codemirror/state';
import { EditorView, lineNumbers, highlightActiveLine, keymap } from '@codemirror/view';
import { defaultKeymap, indentWithTab } from '@codemirror/commands';
import { markdown } from '@codemirror/lang-markdown';
import { javascript } from '@codemirror/lang-javascript';
import { python } from '@codemirror/lang-python';
import { json } from '@codemirror/lang-json';
import { css } from '@codemirror/lang-css';
import { html } from '@codemirror/lang-html';
import { sql } from '@codemirror/lang-sql';
import { yaml } from '@codemirror/lang-yaml';
import { cpp } from '@codemirror/lang-cpp';
import { java } from '@codemirror/lang-java';

function languageFor(name: string) {
  switch (name) {
    case 'markdown': return markdown();
    case 'javascript': case 'jsx': return javascript({ jsx: name === 'jsx' });
    case 'typescript': case 'tsx': return javascript({ typescript: true, jsx: name === 'tsx' });
    case 'python': return python();
    case 'json': return json();
    case 'css': return css();
    case 'html': return html();
    case 'sql': return sql();
    case 'yaml': return yaml();
    case 'cpp': case 'c': return cpp();
    case 'java': return java();
    default: return [];
  }
}

export default function CodeEditor({ value, onChange, language, readOnly = false }: { value: string; onChange?: (value: string) => void; language: string; readOnly?: boolean }) {
  const host = useRef<HTMLDivElement>(null);
  const valueRef = useRef(value);
  const onChangeRef = useRef(onChange);
  onChangeRef.current = onChange;
  useEffect(() => {
    if (!host.current) return undefined;
    const state = EditorState.create({ doc: valueRef.current, extensions: [lineNumbers(), highlightActiveLine(), keymap.of([...defaultKeymap, indentWithTab]), languageFor(language), EditorView.editable.of(!readOnly), EditorState.readOnly.of(readOnly), EditorView.updateListener.of(update => { if (update.docChanged) { const next = update.state.doc.toString(); valueRef.current = next; onChangeRef.current?.(next); } })] });
    const view = new EditorView({ state, parent: host.current });
    return () => view.destroy();
  }, [language, readOnly]);
  return <div className="code-editor" ref={host} aria-label="Source editor" />;
}
