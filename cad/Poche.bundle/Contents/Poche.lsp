;;; ==========================================================================
;;; Poché for AutoCAD                                        version 0.2.0
;;; An AutoCAD add-in (Poche.bundle in %APPDATA%\Autodesk\ApplicationPlugins).
;;; It loads with AutoCAD and adds a "Poché" ribbon tab (Poche.cuix next to this file).
;;; The AutoCAD half of Poché. It works with Poché in Revit:
;;;   POCHEROOMS  here  ->  a rooms file (.csv)  ->  Revit: Rooms from CAD > Place Rooms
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
       (apply fn (list ed (poche:apply m (poche:text-point ed)))))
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
             (apply fn (list (entget e) (poche:apply m (poche:text-point (entget e)))))
             (setq e (entnext e)))))))
    (if (and e (/= typ "ENDBLK")) (setq e (entnext e)))))

(defun poche:csv (s)
  (if (or (vl-string-search "," s) (vl-string-search "\"" s))
    (strcat "\"" (vl-string-subst "\"\"" "\"" s) "\"")
    s))

(defun poche:fmt (n) (rtos n 2 4))

;; ---- shared by the command, the ribbon and the Claude connector ----------------
(defun poche:scan (numlayer numpat mode namelayer / nums names)
  ;; -> (nums names); nums = ((text (x y) layer) ...), names = ((text (x y)) ...)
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
          (if (and namelayer (/= namelayer "") (= lay namelayer) (not (wcmatch s numpat)))
            (setq names (cons (list s p) names))))))))
  (list (reverse nums) names))

(defun poche:write-rooms (path nums names maxd refs lvl / f best bd d)
  ;; refs = (("A/86" (x y)) ("K/74" (x y)))
  (setq f (open path "w"))
  (write-line "#poche-rooms,1" f)
  (write-line (strcat "#source," (poche:csv (getvar "DWGNAME"))) f)
  (write-line (strcat "#units," (itoa (getvar "INSUNITS"))) f)
  (write-line (strcat "#level," (poche:csv (cond (lvl) ("")))) f)
  (foreach r refs
    (if (and (car r) (/= (car r) "") (cadr r))
      (write-line (strcat "#ref," (poche:csv (car r)) "," (poche:fmt (car (cadr r))) "," (poche:fmt (cadr (cadr r)))) f)))
  (write-line "number,name,x,y,layer" f)
  (foreach item nums
    (setq best "" bd maxd)
    (foreach n names
      (setq d (distance (cadr item) (cadr n)))
      (if (< d bd) (setq best (car n) bd d)))
    (write-line (strcat (poche:csv (car item)) "," (poche:csv best) ","
                        (poche:fmt (car (cadr item))) "," (poche:fmt (cadr (cadr item))) ","
                        (poche:csv (caddr item))) f))
  (close f)
  (length nums))

(defun poche:export (numlayer numpat mode namelayer g1 x1 y1 g2 x2 y2 lvl maxd path / r)
  ;; one call that does it all (used by the Claude connector): returns the room count
  (setq r (poche:scan numlayer numpat mode namelayer))
  (poche:write-rooms path (car r) (cadr r) maxd
                     (list (list g1 (list x1 y1)) (list g2 (list x2 y2))) lvl))

(defun poche:text-survey (path / tally f)
  ;; every layer that holds text: count + up to 6 examples, so a room-number layer can be spotted
  (setq tally '())
  (poche:walk (entnext) poche:identity 0
    (function (lambda (e p / s lay cur)
      (setq s (poche:text-of e) lay (cdr (assoc 8 e)))
      (if (and s (/= s ""))
        (if (setq cur (assoc lay tally))
          (setq tally (subst (list lay (1+ (cadr cur))
                                   (if (< (length (caddr cur)) 6) (cons s (caddr cur)) (caddr cur)))
                             cur tally))
          (setq tally (cons (list lay 1 (list s)) tally)))))))
  (setq f (open path "w"))
  (write-line "layer,count,examples" f)
  (foreach row tally
    (write-line (strcat (poche:csv (car row)) "," (itoa (cadr row)) "," (poche:csv (poche:join (reverse (caddr row)) " | "))) f))
  (close f)
  (length tally))

(defun poche:join (lst sep / out)
  (setq out "")
  (foreach x lst (setq out (if (= out "") x (strcat out sep x))))
  out)

;; ---- the command --------------------------------------------------------------
(defun c:POCHEROOMS (/ pick ed numlayer numpat mode namepick namelayer r nums names h
                       ref1 ref2 g1 g2 lvl path)
  (princ "\nPoché · Rooms to Revit")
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
  (setq r (poche:scan numlayer numpat mode namelayer) nums (car r) names (cadr r))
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
  (poche:write-rooms path nums names (* 6.0 h) (list (list g1 ref1) (list g2 ref2)) lvl)
  (princ (strcat "\nSaved " (itoa (length nums)) " rooms to " path))
  (princ "\nIn Revit: Poché > Rooms from CAD > Place Rooms.")
  (princ))

;; ---- help ----------------------------------------------------------------
(defun c:POCHEHELP ()
  (princ "\n\nPOCHÉ FOR AUTOCAD  0.2.0   (works with Poché in Revit)")
  (princ "\n  POCHEROOMS  Pick one room number; Poché finds every room number like it (inside")
  (princ "\n              blocks too), asks for two grid intersections and saves a rooms file.")
  (princ "\n              In Revit: Poché > Rooms from CAD > Place Rooms.")
  (princ "\n  POCHEHELP   This list.")
  (princ "\nWith Claude: the optional poche-autocad connector reads the same data (read only).")
  (princ "\nNothing in your drawing is changed by Poché.\n")
  (textscr)
  (princ))

;; ---- ribbon: load Poche.cuix sitting next to this file -----------------------
(defun poche:home ( / p)
  (setq p (cond ((findfile "Poche.lsp"))
                ((findfile (strcat (getenv "APPDATA") "\\Autodesk\\ApplicationPlugins\\Poche.bundle\\Contents\\Poche.lsp")))))
  (if p (vl-filename-directory p)))

(defun poche:load-ribbon ( / home cuix mgs loaded)
  (vl-load-com)
  (setq home (poche:home) mgs (vla-get-MenuGroups (vlax-get-acad-object)))
  (if (and home (setq cuix (findfile (strcat home "\\Poche.cuix"))))
    (progn
      (vlax-for g mgs (if (= (strcase (vla-get-Name g)) "POCHE") (setq loaded T)))
      (if (not loaded) (vl-catch-all-apply 'vla-Load (list mgs cuix))))))

(vl-catch-all-apply 'poche:load-ribbon nil)
(princ "\nPoché for AutoCAD loaded. Commands: POCHEROOMS, POCHEHELP")
(princ)
