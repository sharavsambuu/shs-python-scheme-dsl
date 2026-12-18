#!/usr/bin/env shs
;;; 06 · worker pool — N workers pull tasks from one channel
;;;
;;; Run:  shs run examples/concurrency/06-worker-pool/worker_pool.scm
;;;
;;; A pool of long-lived worker fibers pulls row tasks from a shared work
;;; channel and pushes finished rows to a results channel; the main fiber puts
;;; the tasks, drains the results and assembles the picture. That is the
;;; fan-out / fan-in shape: the number of workers is independent of the number
;;; of tasks, and a worker that finishes early simply takes the next task.
;;;
;;; Everything is Scheme: the channel is a queue + mutex + condition variable
;;; from (srfi 18), the workers are cooperative threads from the same library,
;;; and the Mandelbrot arithmetic is Scheme float arithmetic.

(import (scheme base) (srfi 18))

;; --- a channel: FIFO queue + mutex + condition variable ----------------------
;; (the same channel as 03-channels, kept here so the folder stays
;; self-contained)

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

;; --- the math: one Mandelbrot row, computed in Scheme -------------------------

(define width 60)
(define height 20)
(define max-iter 25)

(define palette " .:-=+*#%@")

(define (mandelbrot-char cr ci)
  (let loop ((i 0) (zr 0.0) (zi 0.0))
    (cond ((> (+ (* zr zr) (* zi zi)) 4.0)
           (string-ref palette (min 8 (quotient (* i 8) max-iter))))
          ((>= i max-iter) (string-ref palette 8))
          (else (loop (+ i 1)
                      (+ (- (* zr zr) (* zi zi)) cr)
                      (+ (* 2.0 zr zi) ci))))))

(define (mandelbrot-row row)
  (let loop ((col 0) (out '()))
    (if (>= col width)
        (list->string (reverse out))
        (let ((cr (- (* 3.5 (/ col width)) 2.5))
              (ci (- (* 2.0 (/ row height)) 1.0)))
          (loop (+ col 1) (cons (mandelbrot-char cr ci) out))))))

;; --- a worker: pull rows until the pool is closed -----------------------------
;; `thread-yield!` after each row is what makes this a *pool*: a cooperative
;; fiber runs until it yields (or parks on a channel), so without the yield the
;; first worker would take every row. With it, the workers take turns.

(define (worker name work results)
  (let loop ()
    (let ((task (ch-get! work)))
      (if (eq? task 'done)
          (begin
            (display "  [")
            (display name)
            (display "] work channel drained; signing off")
            (newline)
            name)
          (begin
            (ch-put! results (list task (mandelbrot-row task) name))
            (thread-yield!)
            (loop))))))

;; --- the driver ------------------------------------------------------------------

(define (drain results picture)
  ;; collect `height` rows into *picture*; answer the arrival order
  (let collect ((left height) (arrival '()))
    (if (= left 0)
        (reverse arrival)
        (let ((r (ch-get! results)))
          (vector-set! picture (car r) (cadr r))
          (collect (- left 1) (cons r arrival))))))

(define (print-picture picture)
  (display "== the picture ==")
  (newline)
  (let loop ((row 0))
    (when (< row height)
      (display (vector-ref picture row))
      (newline)
      (loop (+ row 1)))))

(define (main)
  (let* ((work (make-channel))
         (results (make-channel))
         (worker-count 4)
         (pool (map (lambda (i)
                      (make-thread
                       (lambda ()
                         (worker (string-append "worker-" (number->string i))
                                 work results))))
                    (iota worker-count)))
         (picture (make-vector height "")))
    (display "== a Mandelbrot row per task, 4 workers pulling from one channel ==")
    (newline)
    (for-each thread-start! pool)
    (for-each (lambda (row) (ch-put! work row)) (iota height))
    (for-each (lambda (_) (ch-put! work 'done)) pool)
    (let ((arrival (drain results picture)))
      (for-each thread-join! pool)
      (display "(main) rows, in the order they came back:")
      (newline)
      (for-each (lambda (r)
                  (display "  row ")
                  (display (car r))
                  (display " by ")
                  (display (caddr r))
                  (newline))
                arrival)
      (newline)
      (print-picture picture))))

(main)
