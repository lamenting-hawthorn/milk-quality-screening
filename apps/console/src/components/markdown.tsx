// Safe Markdown view. The renderer builds React elements. It never writes HTML strings.
// Raw HTML in the source is dropped, images are not loaded, and links must use a safe scheme.
import Markdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'

const SAFE_LINK = /^(https?:|mailto:|#)/i

const components: Components = {
  a({ href, children }) {
    if (!href || !SAFE_LINK.test(href)) return <span>{children}</span>
    return (
      <a href={href} target="_blank" rel="noopener noreferrer nofollow" className="text-brand underline underline-offset-2">
        {children}
      </a>
    )
  },
  // Do not load images from a report. Show the alt text.
  img({ alt }) {
    return <span className="text-muted-foreground">[image: {alt ?? 'none'}]</span>
  },
  h1: ({ children }) => <h1 className="mt-1 mb-3 text-[20px] font-medium tracking-tight">{children}</h1>,
  h2: ({ children }) => <h2 className="mt-5 mb-2 text-[15px] font-medium">{children}</h2>,
  h3: ({ children }) => <h3 className="mt-4 mb-1.5 text-[13.5px] font-medium">{children}</h3>,
  p: ({ children }) => <p className="my-2 leading-relaxed">{children}</p>,
  ul: ({ children }) => <ul className="my-2 list-disc pl-5">{children}</ul>,
  ol: ({ children }) => <ol className="my-2 list-decimal pl-5">{children}</ol>,
  blockquote: ({ children }) => <blockquote className="my-3 rounded-[6px] border-l-2 border-brand bg-muted/50 px-3 py-1 text-muted-foreground">{children}</blockquote>,
  table: ({ children }) => <div className="my-3 overflow-x-auto rounded-[6px] border border-border"><table className="w-full border-collapse text-[12.5px]">{children}</table></div>,
  th: ({ children }) => <th className="border-b border-border bg-muted/50 px-2.5 py-1.5 text-left font-medium">{children}</th>,
  td: ({ children }) => <td className="border-b border-border/60 px-2.5 py-1.5 align-top">{children}</td>,
  code: ({ children }) => <code className="rounded bg-muted px-1 font-mono text-[12px]">{children}</code>,
  hr: () => <hr className="my-4 border-border" />,
}

export function SafeMarkdown({ source }: { source: string }) {
  return (
    <div className="text-[13.5px]">
      <Markdown remarkPlugins={[remarkGfm]} skipHtml components={components}>
        {source}
      </Markdown>
    </div>
  )
}
