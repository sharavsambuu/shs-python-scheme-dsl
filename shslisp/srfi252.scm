;;; SRFI 252 — Property Testing (a subset).
;;;
;;; `test-property` runs a property over generated inputs, one SRFI 64
;;; assertion per run; the generators are SRFI 158 generators over SRFI 194's
;;; random data, so a seeded source makes a run reproducible.
;;;
;;; Documented subset (docs/srfi.md): `test-property`, `test-property-error`,
;;; `test-property-error-type`, `property-test-runner`, and the type
;;; generators — boolean, char, string, symbol, the exact/inexact numbers,
;;; integer/rational/real/number, and list/pair/procedure/vector-generator-of.
;;; No `test-property-skip` / `test-property-expect-fail` (SRFI 64 here has no
;;; skip / expect-fail), no bytevector or complex generators, no shrinking.

(import (srfi 64) (srfi 194))

;; Number of property runs when the caller does not say.
(define default-runs 100)
;; The exact range: the SRFI's sample's default without fixnums.
(define max-exact (expt 2 24))
;; The longest list / string / vector a generator makes.
(define max-size 1001)

;; -- the generators ---------------------------------------------------------

(define boolean-generator (make-random-boolean-generator))

(define exact-integer-generator
  (make-random-integer-generator (- max-exact) max-exact))

(define exact-rational-generator
  (let ((num (make-random-integer-generator (- max-exact) max-exact))
        (den (make-random-integer-generator 1 1000)))
    (lambda () (/ (num) (den)))))

(define exact-real-generator exact-rational-generator)
(define exact-number-generator
  (gsampling exact-integer-generator exact-rational-generator))

(define inexact-real-generator (make-random-real-generator (- 1.0e9) 1.0e9))
(define inexact-integer-generator (gmap exact->inexact exact-integer-generator))
(define inexact-rational-generator (gmap exact->inexact exact-rational-generator))
(define inexact-number-generator
  (gsampling inexact-real-generator inexact-integer-generator inexact-rational-generator))

(define integer-generator (gsampling exact-integer-generator inexact-integer-generator))
(define rational-generator (gsampling exact-rational-generator inexact-rational-generator))
(define real-generator (gsampling exact-real-generator inexact-real-generator))
(define number-generator (gsampling exact-number-generator inexact-number-generator))

(define char-generator
  (make-random-char-generator
   "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"))

(define string-generator
  (make-random-string-generator (make-random-integer-generator 0 16) char-generator))

(define symbol-generator (gmap string->symbol string-generator))

(define (list-generator-of gen)
  ;; The empty list first, then lists of a random length.
  (gcons* '() (gmap (lambda (len) (generator->list gen len))
                    (make-random-integer-generator 0 max-size))))

(define (pair-generator-of gen1 . rest)
  (let ((gen2 (if (null? rest) gen1 (car rest))))
    (gmap cons gen1 gen2)))

(define (procedure-generator-of gen)
  ;; A variadic procedure that answers a generated value.
  (gmap (lambda (x) (lambda args x)) gen))

(define (vector-generator-of gen . rest)
  (let ((max-length (if (null? rest) max-size (car rest))))
    (gcons* (vector)
             (gmap (lambda (len) (generator->vector gen len))
                   (make-random-integer-generator 0 (+ max-length 1))))))

;; -- the runner and the forms -----------------------------------------------

(define (property-test-runner)
  ;; The simple runner, as the SRFI's sample does.
  (test-runner-simple))

(define (prop-args generators)
  (map (lambda (gen) (gen)) generators))

(define (prop-test property generators runs)
  (do ((n 0 (+ n 1)))
      ((>= n runs))
    (test-assert (apply property (prop-args generators)))))

(define (prop-test-error type property generators runs)
  ;; `type` is #t (any error) or a predicate over the caught condition.
  (do ((n 0 (+ n 1)))
      ((>= n runs))
    (if (eq? type #t)
        (test-error (apply property (prop-args generators)))
        (test-error type (apply property (prop-args generators))))))

(define test-property
  (case-lambda
    ((property generators) (prop-test property generators default-runs))
    ((property generators runs) (prop-test property generators runs))))

(define test-property-error
  (case-lambda
    ((property generators) (prop-test-error #t property generators default-runs))
    ((property generators runs) (prop-test-error #t property generators runs))))

(define test-property-error-type
  (case-lambda
    ((type property generators)
     (prop-test-error type property generators default-runs))
    ((type property generators runs)
     (prop-test-error type property generators runs))))
