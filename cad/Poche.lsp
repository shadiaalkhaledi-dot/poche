;;; ==========================================================================
;;; Poché for AutoCAD                                        version 0.1.0
;;; The AutoCAD half of Poché. It works with Poché in Revit:
;;;   POCHEROOMS  here  ->  a rooms file (.csv)  ->  Revit: Rooms > Rooms from CAD
;;;
;;; POCHEROOMS
;;;   1. Pick ONE room number (it can sit inside a block or xref).
;;;      Poché learns its layer and its pattern (M74C01 -> letter digit digit
;;;      letter digit digit) and finds every room number like it, inside
;;;      blocks too.
;;;   2. Optional: pick ONE room name; each number gets the nearest name.
;;;   3. Click two grid intersections and type their grid names (A/86).
;;;      Revit finds the same intersections by name and lines everything up
;;;      (shift, rotation and units).
;;;   4. Save the rooms file.
;;;
;;; Plain AutoLISP (entget / tblobjname), no ActiveX needed. 2D plans
;;; (OCS = WCS). Nothing in the drawing is changed.
;;; ==========================================================================

(defun poche:pattern (s / i c out)
  ;; "M74C01" -> "@##@##" (wcmatch); other characters escaped
  (setq out "" i 1)
  (while (<= i (strlen s))
    (setq c (substr s i 1))
    (setq out (strcat out
      (cond ((wcmatch c "#") "#")
            ((wcmatch c "@") "@")
            ((member c '("." "*" "?" "~" "[" "]" "-" "," "`" "#" "@")) (strcat "`" c))
            (T c))))
    (setq i (1+ i)))
  out)

(defun poche:mtext-plain (s / out i c skip)
  ;; strip MTEXT formatting: \P -> space, {\fArial;...} codes, braces
  (setq out "" i 1)
  (while (<= i (strlen s))
    (setq c (substr s i 1))
    (cond
      ((and (= c "\\") (< i (strlen s)))
       (setq c (substr s (1+ i) 1))
       (cond ((member c '("P" "~")) (setq out (strcat out " ") i (+ i 2)))
             ((member c '("\\" "{" "}")) (setq out (strcat out c) i (+ i 2)))
             (T ;; formatting code up to ';' or a single letter code
              (setq i (+ i 2))
              (if (member (strcase c) '("F" "H" "W" "Q" "T" "A" "C" "S" "P"))
                (while (and (<= i (strlen s)) (/= (substr s i 1) ";")) (setq i (1+ i))))
              (if (and (<= i (strlen s)) (= (substr s i 1) ";")) (setq i (1+ i))))))
      ((member c '("{" "}")) (setq i (1+ i)))
      (T (setq out (strcat out c) i (1+ i)))))
  (vl-string-trim " " out))

(defun poche:text-of (ed / typ s)
  (setq typ (cdr (assoc 0 ed)))
  (cond ((member typ '("TEXT" "ATTRIB")) (vl-string-trim " " (cdr (assoc 1 ed))))
        ((= typ "MTEXT")
         (setq s "")
         (foreach g ed (if (= (car g) 3) (setq s (strcat s (cdr g)))))
         (poche:mtext-plain (strcat s (cdr (assoc 1 ed)))))
        (T nil)))

(defun poche:text-point (ed / typ)
  ;; justified TEXT/ATTRIB use the alignment point (11)
  (setq typ (cdr (assoc 0 ed)))
  (if (and (member typ '("TEXT" "ATTRIB"))
           (or (/= 0 (cond ((cdr (assoc 72 ed))) (0)))
               (/= 0 (cond ((cdr (assoc (if (= typ "TEXT") 73 74) ed))) (0)))))
    (cdr (assoc 11 ed))
    (cdr (assoc 10 ed))))

;; 2D transforms as (a b c d e f):  x' = a x + b y + e ;  y' = c x + d y + f
(setq poche:identity '(1.0 0.0 0.0 1.0 0.0 0.0))
(defun poche:apply (m p)
  (list (+ (* (nth 0 m) (car p)) (* (nth 1 m) (cadr p)) (nth 4 m))
        (+ (* (nth 2 m) (car p)) (* (nth 3 m) (cadr p)) (nth 5 m))))
(defun poche:compose (pm cm)
  ;; parent after child
  (list (+ (* (nth 0 pm) (nth 0 cm)) (* (nth 1 pm) (nth 2 cm)))
        (+ (* (nth 0 pm) (nth 1 cm)) (* (nth 1 pm) (nth 3 cm)))
        (+ (* (nth 2 pm) (nth 0 cm)) (* (nth 3 pm) (nth 2 cm)))
        (+ (* (nth 2 pm) (nth 1 cm)) (* (nth 3 pm) (nth 3 cm)))
        (+ (* (nth 0 pm) (nth 4 cm)) (* (nth 1 pm) (nth 5 cm)) (nth 4 pm))
        (+ (* (nth 2 pm) (nth 4 cm)) (* (nth 3 pm) (nth 5 cm)) (nth 5 pm))))
(defun poche:insert-matrix (ed base / ip sx sy r cs sn a b c d)
  (setq ip (cdr (assoc 10 ed))
        sx (cond ((cdr (assoc 41 ed))) (1.0))
        sy (cond ((cdr (assoc 42 ed))) (1.0))
        r  (cond ((cdr (assoc 50 ed))) (0.0))
        cs (cos r) sn (sin r)
        a (* sx cs) b (- (* sy sn)) c (* sx sn) d (* sy cs))
  (list a b c d
        (- (car ip) (+ (* a (car base)) (* b (cadr base))))
        (- (cadr ip) (+ (* c (car base)) (* d (cadr base))))))

(defun poche:walk (first m depth fn / e ed typ bdef base)
  ;; call (fn ed world-point) for every TEXT/MTEXT/ATTRIB, descending into blocks
  (setq e first)
  (while e
    (setq ed (entget e) typ (cdr (assoc 0 ed)))
    (cond
      ((= typ "ENDBLK") (setq e nil))
      ((and (= depth 0) (= 1 (cdr (assoc 67 ed)))) nil)   ; paper space (title blocks): skip
      ((member typ '("TEXT" "MTEXT"))
       (fn ed (poche:apply m (poche:text-point ed))))
      ((and (= typ "INSERT") (< depth 6))
       (setq bdef (tblobjname "BLOCK" (cdr (assoc 2 ed))))
       (if bdef
         (progn
           (setq base (cdr (assoc 10 (entget bdef))))
           (poche:walk (entnext bdef) (poche:compose m (poche:insert-matrix ed base)) (1+ depth) fn)))
       ;; attributes follow the INSERT in the drawing database
       (if (= 1 (cdr (assoc 66 ed)))
         (progn
           (setq e (entnext e))
           (while (and e (= "ATTRIB" (cdr (assoc 0 (entget e)))))
             (fn (entget e) (poche:apply m (poche:text-point (entget e))))
             (setq e (entnext e)))))))
    (if (and e (/= typ "ENDBLK")) (setq e (entnext e)))))

(defun poche:csv (s)
  (if (or (vl-string-search "," s) (vl-string-search "\"" s))
    (strcat "\"" (vl-string-subst "\"\"" "\"" s) "\"")
    s))

(defun poche:fmt (n) (rtos n 2 4))

(defun c:POCHEROOMS (/ pick ed numlayer numpat mode namepick namelayer found names
                       nums h maxd ref1 ref2 g1 g2 lvl path f item best bd d)
  (princ "\nPoché · Rooms from CAD")
  ;; 1 · example room number
  (setq pick (nentselp "\nPick ONE room number: "))
  (if (not pick) (progn (princ "\nNothing picked.") (exit)))
  (setq ed (entget (car pick)))
  (if (not (member (cdr (assoc 0 ed)) '("TEXT" "MTEXT" "ATTRIB")))
    (progn (princ "\nThat is not a text. Run POCHEROOMS again and pick the room number itself.") (exit)))
  (setq numlayer (cdr (assoc 8 ed))
        numpat   (poche:pattern (poche:text-of ed))
        h        (cond ((cdr (assoc 40 ed))) (1.0)))
  (princ (strcat "\nExample: " (poche:text-of ed) "   layer " numlayer "   pattern " numpat))
  (initget "Both Layer Pattern")
  (setq mode (cond ((getkword "\nMatch by [Both/Layer/Pattern] <Both>: ")) ("Both")))
  ;; 2 · optional example room name
  (initget "None")
  (setq namepick (nentselp "\nPick ONE room name, or Enter for none: "))
  (if (and namepick (listp namepick))
    (setq namelayer (cdr (assoc 8 (entget (car namepick))))))
  ;; scan the whole drawing (model space and everything inside blocks)
  (setq nums '() names '())
  (poche:walk (entnext) poche:identity 0
    (function (lambda (e p / s lay)
      (setq s (poche:text-of e) lay (cdr (assoc 8 e)))
      (if (and s (/= s ""))
        (progn
          (if (cond ((= mode "Layer") (= lay numlayer))
                    ((= mode "Pattern") (wcmatch s numpat))
                    (T (and (= lay numlayer) (wcmatch s numpat))))
            (setq nums (cons (list s p lay) nums)))
          (if (and namelayer (= lay namelayer) (not (wcmatch s numpat)))
            (setq names (cons (list s p) names))))))))
  (princ (strcat "\nFound " (itoa (length nums)) " room numbers"
                 (if namelayer (strcat " and " (itoa (length names)) " names") "") "."))
  (if (null nums) (exit))
  ;; 3 · two grid intersections
  (princ "\nNow two grid intersections, so Revit can line the rooms up.")
  (setq ref1 (getpoint "\nClick grid intersection 1 (Intersection snap): "))
  (setq g1 (getstring T "\nIts grid names, e.g. A/86: "))
  (setq ref2 (getpoint "\nClick grid intersection 2, far from the first: "))
  (setq g2 (getstring T "\nIts grid names, e.g. K/74: "))
  (setq lvl (getstring T "\nRevit level for these rooms (Enter to choose in Revit): "))
  ;; 4 · write
  (setq path (getfiled "Save the Poché rooms file"
                       (strcat (getvar "DWGPREFIX") (vl-filename-base (getvar "DWGNAME")) "_poche_rooms.csv")
                       "csv" 1))
  (if (not path) (exit))
  (setq f (open path "w"))
  (write-line "#poche-rooms,1" f)
  (write-line (strcat "#source," (poche:csv (getvar "DWGNAME"))) f)
  (write-line (strcat "#units," (itoa (getvar "INSUNITS"))) f)
  (write-line (strcat "#level," (poche:csv lvl)) f)
  (if (and ref1 g1 (/= g1 ""))
    (write-line (strcat "#ref," (poche:csv g1) "," (poche:fmt (car ref1)) "," (poche:fmt (cadr ref1))) f))
  (if (and ref2 g2 (/= g2 ""))
    (write-line (strcat "#ref," (poche:csv g2) "," (poche:fmt (car ref2)) "," (poche:fmt (cadr ref2))) f))
  (write-line "number,name,x,y,layer" f)
  (setq maxd (* 6.0 h))
  (foreach item (reverse nums)
    (setq best "" bd maxd)
    (foreach n names
      (setq d (distance (cadr item) (cadr n)))
      (if (< d bd) (setq best (car n) bd d)))
    (write-line (strcat (poche:csv (car item)) "," (poche:csv best) ","
                        (poche:fmt (car (cadr item))) "," (poche:fmt (cadr (cadr item))) ","
                        (poche:csv (caddr item))) f))
  (close f)
  (princ (strcat "\nSaved " (itoa (length nums)) " rooms to " path))
  (princ "\nIn Revit: Poché > Rooms > Rooms from CAD.")
  (princ))

(princ "\nPoché for AutoCAD loaded. Command: POCHEROOMS")
(princ)
