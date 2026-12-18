#!/usr/bin/env shs
;;; 04 · structured concurrency — `with-parallel`, a nursery in pure Scheme
;;;
;;; Run:  shs run examples/concurrency/04-structured-concurrency/structured.scm
;;;
;;; A *nursery* is the Trio-shaped discipline of structured concurrency: tasks
;;; are spawned against a scope, and the scope cannot exit until every task
;;; has. Values come back in task order; the first error propagates **after**
;;; the join-all, so no task is ever abandoned.
;;;
;;; Everything here is Scheme: the macro owns the block shape, `nursery-run`
;;; owns the threads and the join-all, and both are built on (srfi 18).

(import (scheme base) (srfi 18))

;; --- the nursery --------------------------------------------------------------
;; (with-parallel task ...) answers the list of every task's value, in task
;; order — or raises the first task's error, after joining every sibling.

(define-syntax with-parallel
  (syntax-rules ()
    ((with-parallel task ...)
     (nursery-run (list (lambda () task) ...)))))

(define (nursery-run thunks)
  (let ((threads (map (lambda (thunk) (make-thread thunk)) thunks)))
    ;; start them all, then join them all — the block cannot exit early
    (for-each thread-start! threads)
    (let loop ((rest threads) (values '()) (failure #f))
      (if (null? rest)
          (if failure (raise failure) (reverse values))
          (let ((outcome (guard (e (#t (cons 'failed e)))
                          (cons 'ok (thread-join! (car rest))))))
            (if (eq? (car outcome) 'ok)
                (loop (cdr rest) (cons (cdr outcome) values) failure)
                (loop (cdr rest) values
                      (if failure failure (cdr outcome)))))))))

;; --- the workload ---------------------------------------------------------------
;; A "service" spends most of its time WAITING — here, taking turns on the
;; cooperative scheduler (`thread-yield!`) instead of sleeping. While one task
;; waits, the next one runs.

(define (log who msg)
  (display "  [")
  (display who)
  (display "] ")
  (display msg)
  (newline))

(define (io-service name turns)
  (log name "started")
  (let loop ((n turns))
    (if (= n 0)
        (begin
          (log name "done")
          (list name 'io-complete))
        (begin
          (thread-yield!)
          (loop (- n 1))))))

;; --- the run: four services, one nursery -----------------------------------------

(display "== four services in one nursery ==")
(newline)
(define results
  (with-parallel
   (io-service "auth" 3)
   (io-service "billing" 5)
   (io-service "search" 2)
   (io-service "notify" 1)))
(display "  results, in task order: ")
(display results)
(newline)

;; --- the failure case --------------------------------------------------------------
;; One poisoned task. The nursery still joins ALL tasks — no task is left
;; running — and only then does the error propagate. It is shown twice: the raw
;; error caught at the top, and the same failure caught in Scheme by `guard`.

(define (parallel-fail)
  (nursery-run
   (list (lambda () (error "billing: card declined"))
         (lambda () (io-service "search" 2))
         (lambda () (io-service "notify" 1)))))

(define (guarded-fail)
  (guard (e ((error-object? e) (list 'nursery-caught (error-object-message e))))
    (parallel-fail)))

(newline)
(display "== the failure case: one poisoned task ==")
(newline)
(display "  raw error, after the join-all: ")
(guard (e (#t (display (error-object-message e))))
  (parallel-fail))
(newline)
(display "  caught in Scheme as data: ")
(display (guarded-fail))
(newline)
(display "  every sibling ran before the error surfaced: no task outlives the block")
(newline)
