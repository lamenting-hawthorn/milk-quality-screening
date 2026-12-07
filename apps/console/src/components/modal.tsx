// Dialog wrapper. It keeps the props that the console already uses and draws
// the dialog with the BoardUI Modal (React Aria).
import type { ReactNode } from 'react'
import { Modal as BoardModal, ModalBody, ModalFooter, ModalHeader, type ModalSize } from '@/components/base/modal/modal'

export function Modal({ open, onOpenChange, title, description, children, size = 'md', footer, testId }: { testId?: string; open: boolean; onOpenChange: (v: boolean) => void; title: string; description?: ReactNode; children: ReactNode; size?: ModalSize; footer?: ReactNode }) {
  return (
    <BoardModal isOpen={open} onOpenChange={onOpenChange} size={size} data-testid={testId}>
      <ModalHeader title={title} description={description} />
      <ModalBody>{children}</ModalBody>
      {footer && <ModalFooter>{footer}</ModalFooter>}
    </BoardModal>
  )
}
