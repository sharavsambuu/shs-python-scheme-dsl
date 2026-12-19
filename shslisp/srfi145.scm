;;; SRFI 145 — Assumptions.
;;;
;;; (assume obj message ...) evaluates to obj when obj is true; a false obj is
;;; an error — a program that reaches it is invalid. A `debug` build (the
;;; `debug` feature: SHS_DEBUG=1 in the environment) reports it, naming the
;;; expression and the messages; without the feature the check compiles out
;;; and `assume` is just obj, which the SRFI allows (its trivial faithful
;;; implementation is `(assume obj . _) -> obj`).

(cond-expand
  (debug
   (define-syntax assume
     (syntax-rules ()
       ((assume obj message ...)
        (if obj obj (error "assumption failed" 'obj (list message ...))))
       ((assume . _)
        (syntax-error "assume: expected (assume obj message ...)")))))
  (else
   (define-syntax assume
     (syntax-rules ()
       ((assume obj message ...) obj)
       ((assume . _)
        (syntax-error "assume: expected (assume obj message ...)"))))))
