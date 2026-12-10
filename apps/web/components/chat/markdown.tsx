import ReactMarkdown, { defaultUrlTransform } from "react-markdown";
import remarkGfm from "remark-gfm";

/**
 * Renders AI output as Markdown. Raw HTML in the text is never rendered (react-markdown escapes
 * it unless rehype-raw is added, which we do not), and link/image URLs are limited to safe
 * protocols by `defaultUrlTransform` (javascript:, data:, vbscript: are dropped).
 */
export function Markdown({ text }: { text: string }) {
  return (
    <div className="markdown text-[15px] leading-relaxed text-fg">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        skipHtml
        urlTransform={defaultUrlTransform}
        components={{
          a: ({ href, children }) => (
            <a href={href} target="_blank" rel="noopener noreferrer nofollow" className="text-accent-soft underline">
              {children}
            </a>
          ),
          code: ({ className, children }) => (
            <code className={`${className ?? ""} rounded bg-surface-2 px-1 py-0.5 font-mono text-[13px]`}>{children}</code>
          ),
          pre: ({ children }) => (
            <pre className="my-2 overflow-x-auto rounded-lg bg-surface p-3 text-fg [&_code]:bg-transparent [&_code]:p-0 [&_code]:text-fg">
              {children}
            </pre>
          ),
          ul: ({ children }) => <ul className="my-2 list-disc pl-5">{children}</ul>,
          ol: ({ children }) => <ol className="my-2 list-decimal pl-5">{children}</ol>,
          p: ({ children }) => <p className="my-1.5">{children}</p>,
          table: ({ children }) => (
            <div className="my-2 overflow-x-auto">
              <table className="border-collapse text-sm [&_td]:border [&_td]:border-line [&_td]:px-2 [&_td]:py-1 [&_th]:border [&_th]:border-line [&_th]:px-2 [&_th]:py-1">
                {children}
              </table>
            </div>
          ),
        }}
      >
        {text}
      </ReactMarkdown>
    </div>
  );
}
