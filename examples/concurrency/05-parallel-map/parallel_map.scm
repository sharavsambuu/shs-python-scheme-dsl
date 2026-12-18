#!/usr/bin/env shs
;;; 05 · parallel map — a chunked map over cooperative workers
;;;
;;; Run:  shs run examples/concurrency/05-parallel-map/parallel_map.scm
;;;
;;; `par-map` splits the input into contiguous chunks, runs one fiber per
;;; chunk, and joins the results back in input order. It is the data-parallel
;;; sibling of 04's nursery: the shape is `(map f xs)` with the chunks
;;; interleaved on the scheduler.
;;;
;;; The fibers are cooperative: they take turns at yield points, they do not
;;; run at the same instant. The work is the same and the answer is the same
;;; — what the example shows is the *shape*, not a speedup (true CPU
;;; parallelism is a host-process concern, see the top-level README).

(import (scheme base) (srfi 18))

;; --- par-map -------------------------------------------------------------------

(define (take xs n)
  (if (or (= n 0) (null? xs))
      '()
      (cons (car xs) (take (cdr xs) (- n 1)))))

(define (drop xs n)
  (if (or (= n 0) (null? xs))
      xs
      (drop (cdr xs) (- n 1))))

;; contiguous chunks of roughly equal length
(define (chunks xs k)
  (let* ((n (length xs))
         (size (max 1 (quotient (+ n k -1) k))))
    (let loop ((rest xs) (out '()))
      (if (null? rest)
          (reverse out)
          (loop (drop rest size) (cons (take rest size) out))))))

;; (par-map f xs workers) — one fiber per chunk; values in input order.
(define (par-map f xs workers)
  (let* ((parts (chunks xs workers))
         (threads (map (lambda (part)
                         (make-thread (lambda () (map f part))))
                       parts)))
    (for-each thread-start! threads)
    (apply append (map thread-join! threads))))

;; --- the workload: count the primes in each range -------------------------------

(define (prime? n)
  (if (< n 2)
      #f
      (let loop ((d 2))
        (cond ((> (* d d) n) #t)
              ((= 0 (modulo n d)) #f)
              (else (loop (+ d 1)))))))

;; Yielding every 64 candidates is what lets the fibers interleave: a
;; cooperative fiber runs until it yields (or parks on a channel/mutex).
(define (count-primes bounds)
  (let ((start (car bounds))
        (end (cadr bounds)))
    (let loop ((n start) (count 0))
      (if (>= n end)
          count
          (begin
            (when (= 0 (modulo n 64))
              (thread-yield!))
            (loop (+ n 1) (if (prime? n) (+ count 1) count)))))))

(define (range-bounds start end k)
  (let* ((span (max 1 (quotient (+ (- end start) k -1) k))))
    (let loop ((lo start) (out '()))
      (if (>= lo end)
          (reverse out)
          (loop (+ lo span)
                (cons (list lo (min end (+ lo span))) out))))))

;; --- run it ----------------------------------------------------------------------

(define ranges (range-bounds 2 3000 8))

(display "== counting primes in [2, 3000) over 8 chunks ==")
(newline)

(define sequential (map count-primes ranges))
(display "  sequential: ")
(display sequential)
(newline)

(define parallel (par-map count-primes ranges 8))
(display "  par-map:    ")
(display parallel)
(newline)

(display "  totals:     sequential = ")
(display (apply + sequential))
(display ", par-map = ")
(display (apply + parallel))
(newline)
(display "  same answer, same order, same work — the chunks interleaved on the scheduler")
(newline)
