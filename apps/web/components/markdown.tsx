import ReactMarkdown from "react-markdown";
import rehypeSanitize from "rehype-sanitize";
import remarkGfm from "remark-gfm";

/**
 * Renders untrusted model output. Raw HTML is NOT enabled (no rehype-raw) and the output is
 * additionally passed through rehype-sanitize, so scripts, event handlers and javascript: URLs
 * never reach the DOM.
 */
export function Markdown({ children }: { children: string }) {
  return (
    <div className="prose-sm break-words [&_pre]:overflow-x-auto [&_pre]:rounded [&_pre]:bg-zinc-100 [&_pre]:p-2 [&_code]:font-mono">
      <ReactMarkdown remarkPlugins={[remarkGfm]} rehypePlugins={[rehypeSanitize]}>
        {children}
      </ReactMarkdown>
    </div>
  );
}
