;;; SRFI 194 — Random data generators (a subset).
;;;
;;; The uniform generators a property test needs — integers, reals, booleans,
;;; characters, strings — plus the source parameter and `gsampling`. Every
;;; generator is an SRFI 158 generator (a thunk); the randomness is SRFI 27's
;;; source, so `parameterize` over `current-random-source` makes a run
;;; deterministic.
;;;
;;; Documented subset (docs/srfi.md): no byte/width generators, no complex or
;;; distribution generators (normal, exponential, geometric, Poisson,
;;; binomial, zipf), no sphere/ellipsoid/ball generators.

(import (srfi 27))

;; The source every generator is made from: a parameter, so `with-random-source`
;; (or `parameterize`) makes a run reproducible. Generators already made are
;; not affected by a later parameterization — the SRFI's rule.
(define current-random-source (make-parameter default-random-source))

(define (with-random-source random-source thunk)
  (unless (random-source? random-source)
    (error "with-random-source: expected a random source" random-source))
  (parameterize ((current-random-source random-source)) (thunk)))

;; Consecutive substreams of the s'th stream: distinct sources from one seed.
(define (make-random-source-generator s)
  (unless (and (exact-integer? s) (>= s 0))
    (error "make-random-source-generator: expected a nonnegative exact integer" s))
  (let ((substream 0))
    (lambda ()
      (let ((source (make-random-source)))
        (random-source-pseudo-randomize! source s substream)
        (set! substream (+ substream 1))
        source))))

;; Exact integers in [low-bound, up-bound).
(define (make-random-integer-generator low-bound up-bound)
  (unless (and (exact-integer? low-bound)
               (exact-integer? up-bound)
               (< low-bound up-bound))
    (error "make-random-integer-generator: expected exact integers low < up"
           low-bound up-bound))
  (let ((draw (random-source-make-integers (current-random-source)))
        (range (- up-bound low-bound)))
    (lambda () (+ low-bound (draw range)))))

;; Reals in [low-bound, up-bound).
(define (make-random-real-generator low-bound up-bound)
  (unless (and (real? low-bound) (real? up-bound) (< low-bound up-bound))
    (error "make-random-real-generator: expected reals low < up"
           low-bound up-bound))
  (let ((draw (random-source-make-reals (current-random-source)))
        (span (- up-bound low-bound)))
    (lambda () (+ low-bound (* span (draw))))))

(define (make-random-boolean-generator)
  (let ((pick (make-random-integer-generator 0 2)))
    (lambda () (= 1 (pick)))))

;; Characters drawn from a string (or a list of characters).
(define (make-random-char-generator chars)
  (let* ((text (if (string? chars) chars (list->string chars)))
         (n (string-length text)))
    (unless (> n 0)
      (error "make-random-char-generator: expected a nonempty character set"))
    (let ((pick (make-random-integer-generator 0 n)))
      (lambda () (string-ref text (pick))))))

;; Strings of random length over a character set: `length` is an exact
;; nonnegative integer or a generator of lengths; `chars` is a string or a
;; character generator (a procedure).
(define (make-random-string-generator length chars)
  (let ((next-char (if (procedure? chars)
                       chars
                       (make-random-char-generator chars)))
        (next-length (if (procedure? length)
                         length
                         (lambda () length))))
    (lambda ()
      (let loop ((i (next-length)) (acc '()))
        (if (<= i 0)
            (list->string (reverse acc))
            (loop (- i 1) (cons (next-char) acc)))))))

;; One generator over several: pick one at random, call it. An empty
;; `gsampling` answers an end-of-file object, as the SRFI says.
(define (gsampling . generators)
  (let ((gens (list->vector generators)))
    (if (= 0 (vector-length gens))
        (lambda () (eof-object))
        (let ((pick (make-random-integer-generator 0 (vector-length gens))))
          (lambda () ((vector-ref gens (pick))))))))
