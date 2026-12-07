;;; bowerbird.el --- run the bowerbird CLI on the current file  -*- lexical-binding: t; -*-

;; M-x bowerbird [seal|lock|check|lint|factcheck] saves, then runs it in a
;; comint buffer.  seal and lock run `bowerbird seal --attest': the human types
;; their own id there; this package never signs.
;;
;;   (load "/path/to/editors/emacs/bowerbird.el")
;;   (global-set-key (kbd "C-c b s") #'bowerbird)
;;   M-x bowerbird-swq   confirm, seal, then kill the buffer if it worked

;;; Code:

(defvar bowerbird-bin "bowerbird" "The bowerbird executable.")

(defconst bowerbird--subs '("seal" "lock" "check" "lint" "factcheck"))

;;;###autoload
(defun bowerbird (sub)
  "Run bowerbird SUB on the current file.  Bare, SUB is seal."
  (interactive (list (completing-read "bowerbird: " bowerbird--subs nil t nil nil "seal")))
  (unless (member sub bowerbird--subs) (user-error "bowerbird: %s" (string-join bowerbird--subs "|")))
  (let* ((file (buffer-file-name))
         (args (cond ((equal sub "check") "seal --check")
                     ((null file) (user-error "bowerbird: no file in this buffer"))
                     (t (let ((f (shell-quote-argument file)))
                          (pcase sub
                            ("seal" (format "seal -f %s --attest" f))
                            ("lock" (format "seal -f %s --attest --lock" f))
                            (_ (format "%s -f %s -O text" sub f))))))))
    (when (and file (buffer-modified-p)) (save-buffer))
    ;; comint t: the buffer takes input, so the human can type their id
    (compilation-start (concat bowerbird-bin " " args) t
                       (lambda (_) (format "*bowerbird %s*" sub)))))

;;;###autoload
(defun bowerbird-swq ()
  "Confirm, save, seal in a comint buffer, and kill this buffer only if the seal succeeded."
  (interactive)
  (let ((file (or (buffer-file-name) (user-error "bowerbird: no file in this buffer")))
        (src (current-buffer)))
    (unless (y-or-n-p (format "Seal and quit?\n\n%s\n\nThis records YOUR review of these exact bytes.\nNext: set flags, then sign with your own id.\nSeal? " file))
      (user-error "bowerbird: cancelled"))
    (let ((flags (read-string "Extra flags (e.g. --decision accepted, --promote; Enter for none): ")))
      (save-buffer)
      (with-current-buffer
          (compilation-start (format "%s seal -f %s --attest %s" bowerbird-bin (shell-quote-argument file) flags) t
                             (lambda (_) "*bowerbird swq*"))
        (add-hook 'compilation-finish-functions
                  (lambda (buf msg)
                    (if (string-prefix-p "finished" msg)
                        (progn (quit-windows-on buf t) (kill-buffer src))
                      (message "bowerbird: seal failed (%s), not quitting" (string-trim msg))))
                  nil t)))))

(provide 'bowerbird)
;;; bowerbird.el ends here
