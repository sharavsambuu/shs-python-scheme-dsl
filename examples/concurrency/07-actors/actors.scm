#!/usr/bin/env shs
;;; 07 · actors — private state, mailboxes, request/reply
;;;
;;; Run:  shs run examples/concurrency/07-actors/actors.scm
;;;
;;; The actor pattern, in pure Scheme:
;;;
;;; - an actor is a **mailbox** (a channel: queue + mutex + condition variable
;;;   from (srfi 18)) plus a behavior loop running on its own cooperative
;;;   fiber;
;;; - messages are the only traffic in or out — plain Scheme lists like
;;;   `(add 5)`, dispatched on their head;
;;; - **state is private and lives in the loop's argument** — nothing else can
;;;   reach it, which is why the transcript needs zero locks around the work.
;;;
;;; The demo runs three actors: a counter (messages mutate only its own
;;; state), a request/reply exchange with the main fiber (`(get 'main)` sends
;;; the answer back to an address, like Erlang's `!` with self()), and a
;;; five-round ping-pong conversation between two actors.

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

;; --- the registry: actor name -> mailbox -------------------------------------

(define actors '())

(define (register! name box)
  (set! actors (cons (cons name box) actors)))

(define (mailbox-of name)
  (let ((hit (assq name actors)))
    (if hit
        (cdr hit)
        (error "no such actor" name))))

(define (send! name msg) (ch-put! (mailbox-of name) msg))
(define (recv! name) (ch-get! (mailbox-of name)))

(define (log who msg)
  (display "  [")
  (display who)
  (display "] ")
  (display msg)
  (newline))

;; --- the actor loop: six lines -------------------------------------------------
;; A behavior receives (name state msg) and answers the next state; it may
;; `send!` replies while it runs. `'stop` ends the loop — the one message
;; every actor understands.

(define (actor-loop name behavior state)
  (let ((msg (recv! name)))
    (if (eq? msg 'stop)
        (begin
          (log name "received stop; goodbye")
          'stopped)
        (actor-loop name behavior (behavior name state msg)))))

(define (spawn! name behavior initial-state threads)
  (let ((box (make-channel)))
    (register! name box)
    (let ((thread (make-thread
                   (lambda () (actor-loop name behavior initial-state))
                   name)))
      (thread-start! thread)
      (cons thread threads))))

;; --- the behaviors ---------------------------------------------------------------

;; a counter: (add n) mutates only its own state; (get who) answers by sending
;; the current count to `who`'s mailbox
(define (counter-behavior name state msg)
  (case (car msg)
    ((add)
     (let ((next (+ state (cadr msg))))
       (log name (string-append "count -> " (number->string next)))
       next))
    ((get)
     (send! (cadr msg) (list 'count state))
     state)
    (else state)))

;; a relay: (ball n to) bounces the ball to the other actor until n hits 0,
;; then tells 'main the game is over
(define (relay-behavior name state msg)
  (let ((n (cadr msg))
        (to (caddr msg)))
    (log name (string-append "ball " (number->string n) " -> " (if (eq? to 'ping) "ping" "pong")))
    (if (= n 0)
        (begin
          (send! 'main (list 'ping-pong 'done))
          state)
        (begin
          (send! to (list 'ball (- n 1) name))
          state))))

;; --- the demo ----------------------------------------------------------------------

(define (main)
  ;; the main fiber gets a mailbox too, so an actor can answer it
  (register! 'main (make-channel))
  (let ((threads '()))
    (set! threads (spawn! 'counter counter-behavior 0 threads))
    (set! threads (spawn! 'ping relay-behavior 'ready threads))
    (set! threads (spawn! 'pong relay-behavior 'ready threads))

    (display "== a counter actor: (add n), then (get 'main) ==")
    (newline)
    (send! 'counter (list 'add 5))
    (send! 'counter (list 'add 7))
    (send! 'counter (list 'get 'main))
    (let ((answer (recv! 'main)))
      (display "  [main] answer from the counter: ")
      (display answer)
      (newline))

    (newline)
    (display "== ping-pong: five bounces between two actors ==")
    (newline)
    (send! 'ping (list 'ball 5 'pong))
    (let ((result (recv! 'main)))
      (display "  [main] game result: ")
      (display result)
      (newline))

    ;; every actor stops on the same message, and the joins prove they end
    (for-each (lambda (name) (send! name 'stop)) '(counter ping pong))
    (for-each thread-join! threads)
    (display "(main) all actors stopped and joined; no shared state was ever locked")
    (newline)))

(main)
