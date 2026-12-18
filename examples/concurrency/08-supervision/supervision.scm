#!/usr/bin/env shs
;;; 08 · supervision — let it crash, restart with fresh state, give up
;;;
;;; Run:  shs run examples/concurrency/08-supervision/supervision.scm
;;;
;;; Erlang's one big idea: an actor that hits an error does not patch itself up
;;; mid-flight — it **crashes**, its supervisor notices, and the actor comes
;;; back fresh: same behavior, **clean state**.
;;;
;;; Everything is Scheme: the actor is the mailbox + loop from 07-actors, the
;;; crash signal is the interpreter's own error object (`thread-join!` re-raises
;;; what the actor's fiber raised), and the supervisor catches it with `guard`
;;; — the supervisor's decision is data-driven (`last words: ...`).

(import (scheme base) (srfi 18))

;; --- a channel: FIFO queue + mutex + condition variable ----------------------

(define-record-type <channel>
  (make-channel-raw queue mutex cv)
  channel?
  (queue channel-queue set-channel-queue!)
  (mutex channel-mutex)
  (cv channel-cv))

(define (make-channel)
  (make-channel-raw '() (make-mutex) (make-condition-variable)))

(define (ch-put! ch value)
  (let ((m (channel-mutex ch)))
    (mutex-lock! m)
    (set-channel-queue! ch (append (channel-queue ch) (list value)))
    (condition-variable-signal! (channel-cv ch))
    (mutex-unlock! m)))

(define (ch-get! ch)
  (let ((m (channel-mutex ch)))
    (mutex-lock! m)
    (let wait ()
      (when (null? (channel-queue ch))
        (mutex-unlock! m (channel-cv ch))
        (mutex-lock! m)
        (wait)))
    (let ((value (car (channel-queue ch))))
      (set-channel-queue! ch (cdr (channel-queue ch)))
      (mutex-unlock! m)
      value)))

(define (log who msg)
  (display "  [")
  (display who)
  (display "] ")
  (display msg)
  (newline))

;; --- the behavior: no error handling at all -----------------------------------
;; Crashing is its whole strategy; recovery is the supervisor's job. The
;; business rule here is "a count above 100 means the state is poisoned".

(define (counter-behavior name state msg)
  (case (car msg)
    ((add)
     (let ((next (+ state (cadr msg))))
       (log name (string-append "count -> " (number->string next)))
       (if (> next 100)
           (error "counter: poisoned state detected")
           next)))
    (else state)))

;; --- one life: a fresh mailbox, fresh state, the scripted messages ------------
;; Answers the actor's final value; raises what the actor raised.

(define (run-life name behavior script)
  (let* ((box (make-channel))
         (thread (make-thread
                  (lambda ()
                    (let loop ((state 0))
                      (let ((msg (ch-get! box)))
                        (if (eq? msg 'stop)
                            (begin
                              (log name "clean stop")
                              state)
                            (loop (behavior name state msg)))))))))
    (thread-start! thread)
    (for-each (lambda (m) (ch-put! box m)) script)
    (thread-join! thread)))

;; --- the supervisor: let it crash, restart, give up ---------------------------

(define (supervise name behavior script max-restarts)
  (let loop ((restarts 0))
    (log "supervisor"
         (string-append "starting " name " (life " (number->string (+ restarts 1)) ")"))
    (let ((outcome (guard (e (#t (cons 'crashed e)))
                     (run-life name behavior script)
                     (cons 'ok #f))))
      (if (eq? (car outcome) 'crashed)
          (if (< restarts max-restarts)
              (begin
                (log "supervisor"
                     (string-append "crashed — restarting "
                                    (number->string (+ restarts 1)) "/"
                                    (number->string max-restarts)
                                    ", state reset"))
                (loop (+ restarts 1)))
              (begin
                (log "supervisor"
                     (string-append "used all " (number->string max-restarts)
                                    " restarts — giving up, actor declared dead"))
                (log "supervisor"
                     (string-append "last words: "
                                    (error-object-message (cdr outcome))))))
          (log "supervisor" "actor finished cleanly")))))

;; --- the demo ------------------------------------------------------------------

(display "== supervision: a counter that crashes on poisoned state ==")
(newline)
(supervise "count" counter-behavior '((add 42) (add 100)) 3)
(newline)
(display "  each life started from 0 again: state never survives a crash")
(newline)
