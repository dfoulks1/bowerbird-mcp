" bowerbird.vim: the bowerbird CLI from inside vim, on the current file.
" :Bower [seal|lock|check|lint|factcheck] saves, then runs it in a terminal.
" Bare :Bower seals. seal and lock open `bowerbird seal --attest`: the human
" types their own id there; this plugin never signs.
if exists('g:loaded_bowerbird') || &compatible | finish | endif
let g:loaded_bowerbird = 1

let s:bin = get(g:, 'bowerbird_bin', 'bowerbird')

function! s:term(cmd) abort
  if !exists(':terminal') | echoerr 'bowerbird: needs :terminal (Vim 8.1+ or Neovim)' | return | endif
  execute 'botright 12split | terminal ' . a:cmd
endfunction


" :Swq: confirm, write, seal in a terminal, quit only if the seal succeeded.
function! s:swq() abort
  if &buftype !=# '' || expand('%') ==# '' | echoerr 'bowerbird: no file in this buffer' | return | endif
  let l:file = expand('%:p')
  let l:ok = confirm("Seal and quit?\n\n" . l:file . "\n\nThis records YOUR review of these exact bytes.\nNext: set flags, then sign with your own id.", "&Seal\n&Cancel", 2, 'Warning')
  if l:ok != 1 | echo 'bowerbird: cancelled' | return | endif
  let l:flags = input('Extra flags (e.g. --decision accepted, --promote; Enter for none): ')
  silent update
  let l:win = win_getid()
  let l:cmd = ['sh', '-c', s:bin . ' seal -f ' . shellescape(l:file) . ' --attest ' . l:flags]
  let l:Done = {status -> s:swq_done(status, l:win)}
  botright 12split
  if has('nvim')
    call termopen(l:cmd, {'on_exit': {_j, st, _e -> l:Done(st)}})
  else
    call term_start(l:cmd, {'curwin': 1, 'exit_cb': {_j, st -> l:Done(st)}})
  endif
endfunction

function! s:swq_done(status, win) abort
  if a:status != 0 | echohl ErrorMsg | echo 'bowerbird: seal failed (' . a:status . '), not quitting' | echohl None | return | endif
  bwipeout!
  call win_gotoid(a:win)
  quit
endfunction

let s:subs = ['seal', 'lock', 'check', 'lint', 'factcheck']

" file-scoped subs save first; check is collection-wide and needs no file.
function! s:bower(sub) abort
  let l:sub = a:sub ==# '' ? 'seal' : a:sub
  if index(s:subs, l:sub) < 0 | echoerr 'bowerbird: :Bower ' . join(s:subs, '|') | return | endif
  if l:sub ==# 'check' | return s:term(s:bin . ' seal --check') | endif
  if &buftype !=# '' || expand('%') ==# '' | echoerr 'bowerbird: no file in this buffer' | return | endif
  silent update
  let l:f = shellescape(expand('%:p'))
  let l:cmd = {'seal': 'seal -f ' . l:f . ' --attest', 'lock': 'seal -f ' . l:f . ' --attest --lock',
        \ 'lint': 'lint -f ' . l:f . ' -O text', 'factcheck': 'factcheck -f ' . l:f . ' -O text'}[l:sub]
  call s:term(s:bin . ' ' . l:cmd)
endfunction

function! s:complete(lead, ...) abort
  return filter(copy(s:subs), 'v:val =~# "^" . a:lead')
endfunction

command! Swq call s:swq()
command! -nargs=? -complete=customlist,s:complete Bower call s:bower(<q-args>)

nnoremap <silent> <Plug>(bowerbird-seal) :Bower seal<CR>
if !hasmapto('<Plug>(bowerbird-seal)') && get(g:, 'bowerbird_map', 1)
  nmap <leader>bs <Plug>(bowerbird-seal)
endif
