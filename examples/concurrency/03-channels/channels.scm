#!/usr/bin/env shs
;;; 03 · channels — competing consumers over a shared channel
;;;
;;; Run:  shs run examples/concurrency/03-channels/channels.scm
;;;
;;; Two worker fibers pull orders from one shared work channel, process them,
;;; and push results to a results channel that the main fiber drains. Every
;;; piece is Scheme: a channel is a queue, a mutex and a condition variable
;;; from (srfi 18), and the workers are cooperative threads from the same
;;; library — no host Python, no threads module, no queue module.
;;;
;;; What to notice: the transcript interleaves — worker-a and worker-b take
;;; turns at the channel — and no lock protects the *work*: each fiber has its
;;; own local state, and the channel is the only thing two fibers share.
;;; Cooperative fibers run one at a time, so even the log needs no lock.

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

;; (ch-put! ch value) — append and wake one waiting consumer.
(define (ch-put! ch value)
  (let ((m (channel-mutex ch)))
    (mutex-lock! m)
    (set-channel-queue! ch (append (channel-queue ch) (list value)))
    (condition-variable-signal! (channel-cv ch))
    (mutex-unlock! m)))

;; (ch-get! ch) — take the oldest value, parking on the condition variable
;; while the channel is empty. That parking is the whole of "waiting": a fiber
;; that parks hands the baton to the next runnable fiber.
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

;; --- the log: no lock needed — cooperative fibers take turns -----------------

(define (log who msg)
  (display "  [")
  (display who)
  (display "] ")
  (display msg)
  (newline))

;; --- the worker: a behavior loop over its own local state --------------------

(define (checksum task)
  (fold + 0 (map char->integer (string->list task))))

(define (worker name work results)
  (let loop ()
    (let ((task (ch-get! work)))
      (if (eq? task 'done)
          (begin (log name "work channel drained; signing off") name)
          (begin
            (log name (string-append "picked up " task))
            ;; the payload takes "turns": yield the baton so the other worker
            ;; can pick up the next order while this one is in flight
            (let spin ((n 3))
              (when (> n 0)
                (thread-yield!)
                (spin (- n 1))))
            (ch-put! results (list name task (checksum task)))
            (loop))))))

;; --- the driver ---------------------------------------------------------------

(define (main)
  (let ((work (make-channel))
        (results (make-channel)))
    (let ((a (make-thread (lambda () (worker "worker-a" work results)) 'worker-a))
          (b (make-thread (lambda () (worker "worker-b" work results)) 'worker-b)))
      (display "== two workers, one work channel, one results channel ==")
      (newline)
      (display "(main) spawning workers; tasks: 8 orders of work")
      (newline)
      (thread-start! a)
      (thread-start! b)
      (for-each (lambda (task) (ch-put! work task))
                '("order-01" "order-02" "order-03" "order-04"
                  "order-05" "order-06" "order-07" "order-08"))
      (ch-put! work 'done)          ; one poison pill per worker
      (ch-put! work 'done)
      (let collect ((left 8) (seen '()) (total 0))
        (if (= left 0)
            (begin
              (display "(main) results, in the order they came back:")
              (newline)
              (for-each (lambda (r)
                          (display "  ")
                          (display r)
                          (newline))
                        (reverse seen))
              (display "(main) total checksum = ")
              (display total)
              (newline)
              (thread-join! a)
              (thread-join! b)
              (display "(main) both workers joined; the channel was the only shared thing")
              (newline))
            (let ((r (ch-get! results)))
              (collect (- left 1) (cons r seen) (+ total (caddr r)))))))))

(main)
