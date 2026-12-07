// Safe Markdown view. The renderer builds React elements. It never writes HTML strings.
// Raw HTML in the source is dropped, images are not loaded, and links must use a safe scheme.
import Markdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'

const SAFE_LINK = /^(https?:|mailto:|#)/i

const components: Components = {
  a({ href, children }) {
    if (!href || !SAFE_LINK.test(href)) return <span>{children}</span>
    return (
      <a href={href} target="_blank" rel="noopener noreferrer nofollow" className="text-status-blue-text underline underline-offset-2">
        {children}
      </a>
    )
  },
  // Do not load images from a report. Show the alt text.
  img({ alt }) {
    return <span className="text-text-secondary">[image: {alt ?? 'none'}]</span>
  },
  h1: ({ children }) => <h1 className="mt-1 mb-3 text-title-2-medium">{children}</h1>,
  h2: ({ children }) => <h2 className="mt-5 mb-2 text-headline-medium">{children}</h2>,
  h3: ({ children }) => <h3 className="mt-4 mb-1.5 text-body-2-medium">{children}</h3>,
  p: ({ children }) => <p className="my-2 leading-relaxed">{children}</p>,
  ul: ({ children }) => <ul className="my-2 list-disc pl-5">{children}</ul>,
  ol: ({ children }) => <ol className="my-2 list-decimal pl-5">{children}</ol>,
  blockquote: ({ children }) => <blockquote className="my-3 rounded-md border-l-2 border-status-blue-text/30 bg-background-secondary-default px-3 py-1 text-text-secondary">{children}</blockquote>,
  table: ({ children }) => <div className="my-3 overflow-x-auto rounded-md border border-separator-border"><table className="w-full border-collapse text-caption-1-regular">{children}</table></div>,
  th: ({ children }) => <th className="border-b border-separator-border bg-background-secondary-default px-2.5 py-1.5 text-left text-body-2-medium">{children}</th>,
  td: ({ children }) => <td className="border-b border-separator-border px-2.5 py-1.5 align-top">{children}</td>,
  code: ({ children }) => <code className="rounded bg-background-secondary-default px-1 font-mono text-caption-1-regular">{children}</code>,
  hr: () => <hr className="my-4 border-separator-border" />,
}

export function SafeMarkdown({ source }: { source: string }) {
  return (
    <div className="text-body-2-regular">
      <Markdown remarkPlugins={[remarkGfm]} skipHtml components={components}>
        {source}
      </Markdown>
    </div>
  )
}
