"""Assembles the code the client injects into the running game, and writes tec2/hook_code.py.

Only needed if you change the assembly below. Needs: pip install keystone-engine
Run from anywhere: python tools/build_hooks.py
"""
import pathlib
from keystone import *
F=dict(magic=0,heartbeat=0x10,match=0x18,counter=0x1c,shopmask=0x20,blocked=0x24,floorlimit=0x28,maxfloor=0x2c,boss=0x30,
 pending=0x34,rindex=0x38,rid=0x3c,rgold=0x40,bind=0x44,ready=0x48,cooldown=0x4c,token=0x50,excl=0x60,tbl=0x80,chests=0x180,consumed=0x1c0,leaving=0x200,fillers=0x204,suppress=0x208,rgem=0x20c,rng=0x210,rate=0x218,cap=0x240,crystals=0x280,ccap=0x2c0,cconsumed=0x300)
T=['switches','shops','floor','incave','deepest','gold','update','byid','newitem','additem','popup','tlsslot','tlsoff','tlsiat','chestnormal','chestskip','hp','gamemode','gonext','usewings','gaingold','gemcont','gainstat','gems']
CODE=0x400
TOK,CNT,BITS=70,86,10
src=r'''
hook_frame:
 push rbx
 push rsi
 push rdi
 sub rsp, 0x80
 mov rbx, rcx
 inc qword ptr [rip+heartbeat]
 mov dword ptr [rip+ready], 0
 test rbx, rbx
 je f_done
 cmp dword ptr [rip+bind], 0
 je f_nobind
 call getsw
 test r10, r10
 je f_nobind
 movdqu xmm0, xmmword ptr [rip+token]
 movdqu xmmword ptr [r10+TOK], xmm0
 mov qword ptr [r10+CNT], 0
 mov word ptr [r10+CNT+8], 0
 mov dword ptr [rip+bind], 0
f_nobind:
 call check
 mov dword ptr [rip+match], eax
 test eax, eax
 je f_done
 mov rsi, r10
 xor eax, eax
 mov ecx, 9
f_cnt:
 add eax, eax
 movzx edx, byte ptr [rsi+rcx+CNT]
 and edx, 1
 or eax, edx
 dec ecx
 jns f_cnt
 mov dword ptr [rip+counter], eax
 mov rax, [rip+t_incave]
 cmp byte ptr [rax], 0
 je f_shops
 mov rax, [rip+t_floor]
 mov eax, dword ptr [rax]
 cmp eax, dword ptr [rip+maxfloor]
 jle f_shops
 mov dword ptr [rip+maxfloor], eax
f_shops:
 cmp dword ptr [rip+leaving], 0
 je f_stay
 cmp byte ptr [rbx+0x1a], 0
 jne f_stay
 mov dword ptr [rip+leaving], 0
 mov rcx, rbx
 call qword ptr [rip+t_usewings]
f_stay:
 mov rax, [rip+t_shops]
 mov rax, [rax]
 test rax, rax
 je f_ready
 mov r8d, dword ptr [rax+0x10]
 mov r9, [rax+0x18]
 test r9, r9
 je f_ready
 mov edx, dword ptr [rip+shopmask]
 xor ecx, ecx
f_sh:
 cmp ecx, r8d
 jge f_ready
 cmp ecx, 10
 jge f_ready
 bt edx, ecx
 setc al
 mov byte ptr [r9+rcx], al
 inc ecx
 jmp f_sh
f_ready:
 cmp byte ptr [rbx+0x354], 0
 je f_done
 cmp byte ptr [rbx+0x180], 0
 jne f_done
 cmp byte ptr [rbx+0x78], 0
 jne f_done
 cmp byte ptr [rbx+0x48], 0
 jne f_done
 cmp byte ptr [rbx+0xa0], 0
 jne f_done
 cmp qword ptr [rbx+0x10], 0
 je f_done
 cmp qword ptr [rbx+0x58], 0
 je f_done
 cmp qword ptr [rbx+0x160], 0
 je f_done
 mov rax, [rip+t_hp]
 cmp dword ptr [rax], 0
 jle f_done
 mov dword ptr [rip+ready], 1
 cmp dword ptr [rip+cooldown], 0
 je f_give
 dec dword ptr [rip+cooldown]
 jmp f_done
f_give:
 cmp dword ptr [rip+pending], 0
 je f_done
 mov eax, dword ptr [rip+rindex]
 cmp eax, dword ptr [rip+counter]
 jne f_clear
 cmp eax, 1023
 jge f_clear
 mov eax, dword ptr [rip+rid]
 test eax, eax
 je f_gold
 mov edx, eax
 mov rcx, rbx
 call giveitem
 test eax, eax
 je f_clear
f_gold:
 mov ecx, dword ptr [rip+rgold]
 test ecx, ecx
 je f_nogold
 call qword ptr [rip+t_gaingold]
f_nogold:
 mov ecx, dword ptr [rip+rgem]
 test ecx, ecx
 je f_nogem
 dec ecx
 mov eax, ecx
 cmp eax, 6
 jne f_gem
 dec eax
f_gem:
 mov rdx, [rip+t_gems]
 inc dword ptr [rdx+rax*4]
 call qword ptr [rip+t_gainstat]
f_nogem:
 call getsw
 test r10, r10
 je f_clear
 mov eax, dword ptr [rip+counter]
 inc eax
 mov dword ptr [rip+counter], eax
 xor ecx, ecx
f_wr:
 bt eax, ecx
 setc dl
 mov byte ptr [r10+rcx+CNT], dl
 inc ecx
 cmp ecx, 10
 jl f_wr
 mov dword ptr [rip+cooldown], 45
f_clear:
 mov dword ptr [rip+pending], 0
f_done:
 mov rcx, rbx
 call qword ptr [rip+t_update]
 add rsp, 0x80
 pop rdi
 pop rsi
 pop rbx
 ret

giveitem:
 push rbx
 sub rsp, 0x80
 mov rbx, rcx
 lea rcx, [rsp+0x40]
 call qword ptr [rip+t_byid]
 xor eax, eax
 cmp qword ptr [rsp+0x40], 0
 je v_x
 mov rcx, [rip+t_tlsslot]
 mov ecx, dword ptr [rcx]
 cmp ecx, 0x40
 jge v_tlscall
 mov rax, [rip+t_tlsoff]
 mov eax, dword ptr [rax]
 mov rax, qword ptr gs:[rax]
 jmp v_tls
v_tlscall:
 mov rax, [rip+t_tlsiat]
 call qword ptr [rax]
v_tls:
 mov rdx, rax
 mov word ptr [rsp+0x48], 1
 lea r9, [rsp+0x48]
 lea r8, [rsp+0x40]
 lea rcx, [rsp+0x50]
 call qword ptr [rip+t_newitem]
 mov qword ptr [rsp+0x58], 1
 mov word ptr [rsp+0x60], 1
 mov word ptr [rsp+0x68], 0
 lea rax, [rsp+0x68]
 mov qword ptr [rsp+0x20], rax
 lea r9, [rsp+0x60]
 lea r8, [rsp+0x58]
 lea rdx, [rsp+0x50]
 lea rcx, [rsp+0x70]
 call qword ptr [rip+t_additem]
 lea rdx, [rsp+0x50]
 mov rcx, rbx
 call qword ptr [rip+t_popup]
 mov eax, 1
v_x:
 add rsp, 0x80
 pop rbx
 ret

getsw:
 xor r10d, r10d
 mov rax, [rip+t_switches]
 mov rax, [rax]
 test rax, rax
 je g_x
 cmp dword ptr [rax+0x10], 100
 jl g_x
 mov r10, [rax+0x18]
g_x:
 ret

check:
 call getsw
 xor eax, eax
 test r10, r10
 je c_x
 movdqu xmm0, xmmword ptr [rip+token]
 movdqu xmm1, xmmword ptr [r10+TOK]
 pcmpeqb xmm0, xmm1
 pmovmskb edx, xmm0
 cmp edx, 0xffff
 jne c_x
 cmp dword ptr [rip+token], 0
 jne c_y
 cmp dword ptr [rip+token+4], 0
 je c_x
c_y:
 inc eax
c_x:
 ret

hook_chest:
 push rcx
 sub rsp, 8
 cmp dword ptr [rdi+0x380], 1
 jne h_norm
 call check
 test eax, eax
 je h_norm
 mov rax, [rdi+0x370]
 test rax, rax
 je h_norm
 mov rax, [rax+0x328]
 test rax, rax
 je h_norm
 mov rax, [rax+8]
 test rax, rax
 je h_norm
 mov eax, dword ptr [rax+0x30]
 mov rcx, [rip+t_floor]
 cmp dword ptr [rcx], 100
 jne h_notboss
 cmp eax, 1165
 je h_boss
 cmp byte ptr [r10+0x13], 0
 je h_notboss
h_boss:
 mov dword ptr [rip+boss], 1
 jmp h_skip
h_notboss:
 xor ecx, ecx
 lea r8, [rip+excl]
h_ex:
 cmp eax, dword ptr [r8+rcx*4]
 je h_norm
 inc ecx
 cmp ecx, 8
 jl h_ex
 call section
 lea r8, [rip+chests]
 lea r9, [rip+cap]
 mov ecx, dword ptr [r8+rax*4]
 cmp ecx, dword ptr [r9+rax*4]
 jge h_filler
 inc dword ptr [r8+rax*4]
 jmp h_skip
h_filler:
 inc dword ptr [rip+fillers]
 mov rcx, [rip+t_floor]
 mov eax, dword ptr [rcx]
 mov ecx, 3
 cmp eax, 25
 jl h_pick
 mov ecx, 5
 cmp eax, 50
 jl h_pick
 mov ecx, 7
h_pick:
 call random
 test eax, eax
 je h_gold
 dec eax
 mov ecx, eax
 and ecx, 1
 shr eax, 1
 imul edx, eax, 5
 add edx, 5
 imul ecx, ecx, 15
 add edx, ecx
h_potion:
 mov rcx, [rip+t_mapstate]
 mov rcx, [rcx]
 call giveitem
 test eax, eax
 jne h_skip
h_gold:
 mov rcx, [rip+t_floor]
 imul ecx, dword ptr [rcx], 10
 call qword ptr [rip+t_gaingold]
h_skip:
 mov byte ptr [rdi+0x338], 1
 add rsp, 8
 pop rcx
 jmp qword ptr [rip+t_chestskip]
h_norm:
 add rsp, 8
 pop rcx
 mov rax, [rip+t_mapstate]
 mov rax, [rax]
 jmp qword ptr [rip+t_chestnormal]

section:
 mov rax, [rip+t_floor]
 mov eax, dword ptr [rax]
 dec eax
 js n_low
 xor edx, edx
 mov ecx, 10
 div ecx
 cmp eax, 5
 jl n_x
 dec eax
 cmp eax, 8
 jle n_x
 mov eax, 8
 ret
n_low:
 xor eax, eax
n_x:
 ret

wanted:
 call check
 test eax, eax
 je w_x
 call section
 lea r8, [rip+crystals]
 lea r9, [rip+ccap]
 lea r8, [r8+rax*4]
 mov ecx, dword ptr [r8]
 cmp ecx, dword ptr [r9+rax*4]
 setl al
 movzx eax, al
w_x:
 ret

random:
 rdtsc
 shl rdx, 32
 or rax, rdx
 add rax, qword ptr [rip+rng]
 movabs rdx, 0x9e3779b97f4a7c15
 add rax, rdx
 mov r8, rax
 shr r8, 30
 xor rax, r8
 movabs rdx, 0xbf58476d1ce4e5b9
 imul rax, rdx
 mov r8, rax
 shr r8, 27
 xor rax, r8
 movabs rdx, 0x94d049bb133111eb
 imul rax, rdx
 mov r8, rax
 shr r8, 31
 xor rax, r8
 mov qword ptr [rip+rng], rax
 shr rax, 32
 mov ecx, ecx
 imul rax, rcx
 shr rax, 32
 ret

hook_spawn:
 call check
 test eax, eax
 je p_normal
 mov ecx, 100
 call random
 cmp eax, dword ptr [rip+rate]
 jge p_none
 call wanted
 test eax, eax
 je p_normal
 mov rax, [rip+t_floor]
 mov eax, dword ptr [rax]
 ret
p_none:
 mov eax, 1000000
 ret
p_normal:
 mov rax, [rip+t_deepest]
 mov eax, dword ptr [rax]
 ret

hook_gem:
 push rbx
 sub rsp, 0x20
 mov rbx, rcx
 call wanted
 test eax, eax
 je m_go
 inc dword ptr [r8]
 mov dword ptr [rip+suppress], 1
 cmp dword ptr [rbx+0x370], 5
 jne m_go
 mov dword ptr [rbx+0x370], 0
m_go:
 mov rcx, rbx
 jmp qword ptr [rip+t_gemcont]

hook_gain:
 cmp dword ptr [rip+suppress], 0
 je a_normal
 mov dword ptr [rip+suppress], 0
 cmp ecx, 6
 jne a_undo
 dec ecx
a_undo:
 mov rax, [rip+t_gems]
 movsxd rcx, ecx
 dec dword ptr [rax+rcx*4]
 dec dword ptr [rax+rcx*4+0x18]
 ret
a_normal:
 jmp qword ptr [rip+t_gainstat]

hook_stairs:
 push rbx
 sub rsp, 0x20
 mov rbx, rcx
 call check
 test eax, eax
 je s_go
 mov rax, [rip+t_floor]
 mov eax, dword ptr [rax]
 cmp eax, dword ptr [rip+floorlimit]
 jl s_go
 mov byte ptr [rbx+0x2d1], 0
 mov byte ptr [rbx+0x7a], 1
 mov dword ptr [rip+leaving], 1
 inc dword ptr [rip+blocked]
 add rsp, 0x20
 pop rbx
 ret
s_go:
 mov rcx, rbx
 add rsp, 0x20
 pop rbx
 jmp qword ptr [rip+t_gonext]

'''
T.append('mapstate')
import re
def build():
    # keystone lacks extern symbols at fixed addr in rip form; resolve [rip+name] iteratively
    ks=Ks(KS_ARCH_X86,KS_MODE_64)
    names={k:v for k,v in F.items()}; names.update({'t_'+n:F['tbl']+8*i for i,n in enumerate(T)})
    out=b''; labels={}; items=[]
    lines=[l.strip() for l in src.split('\n') if l.strip()]
    lines=[re.sub(r'\bTOK\b',str(TOK),re.sub(r'\bCNT\b',str(CNT),l)) for l in lines]
    def asm(l,addr,lab):
        m=re.match(r'(j\w+|call) (\w+)$',l)
        if m and m[2] in L:  # near forms, fixed length
            d=lab.get(m[2],addr)
            if m[1]=='call': return b'\xe8'+((d-addr-5)&0xffffffff).to_bytes(4,'little')
            if m[1]=='jmp': return b'\xe9'+((d-addr-5)&0xffffffff).to_bytes(4,'little')
            cc=dict(je=4,jne=5,jl=0xc,jge=0xd,jle=0xe,jg=0xf,jns=9,js=8)[m[1]]
            return bytes([0x0f,0x80|cc])+((d-addr-6)&0xffffffff).to_bytes(4,'little')
        m=re.search(r'\[rip\+(\w+?)(\+\d+)?\]',l)
        if m:
            tgt=names[m[1]]+int(m[2] or 0)
            enc=bytes(ks.asm(l.replace(m[0],'[rip+0x11223344]'))[0])
            k=enc.index(bytes.fromhex('44332211')); n=len(enc)
            return enc[:k]+((tgt-addr-n)&0xffffffff).to_bytes(4,'little')+enc[k+4:]
        return bytes(ks.asm(l)[0])
    L={l[:-1] for l in lines if l.endswith(':')}
    for _ in range(2):
        a=CODE; out=b''; new={}
        for l in lines:
            if l.endswith(':'): new[l[:-1]]=a; continue
            e=asm(l,a,labels); out+=e; a+=len(e)
        labels=new
    return out,labels

if __name__ == '__main__':
    c,l=build(); h=c.hex()
    o='"""Machine code injected into the running game. Generated from the assembly source; do not edit by hand."""\n\n'
    o+=f'CODE_OFFSET = {0x400:#x}\nHOOK_FRAME = {l["hook_frame"]:#x}\nHOOK_CHEST = {l["hook_chest"]:#x}\nHOOK_STAIRS = {l["hook_stairs"]:#x}\nHOOK_SPAWN = {l["hook_spawn"]:#x}\nHOOK_GEM = {l["hook_gem"]:#x}\nHOOK_GAIN = {l["hook_gain"]:#x}\nTOKEN_SWITCH = {TOK}\nCOUNTER_SWITCH = {CNT}\n\nFIELDS = {{\n'+''.join(f'    "{k}": {v:#x},\n' for k,v in F.items() if k not in('tbl',))+'}\n'
    o+=f'TABLE_OFFSET = {F["tbl"]:#x}\nTABLE = (\n'+''.join(f'    "{x}",\n' for x in T)+')\n\nCODE = bytes.fromhex(\n'+''.join(f'    "{h[i:i+96]}"\n' for i in range(0,len(h),96))+')\n'
    target = pathlib.Path(__file__).resolve().parent.parent / 'tec2' / 'hook_code.py'
    target.write_text(o, encoding='utf-8', newline='\n')
    print('Wrote', target, len(c), 'bytes of code')
