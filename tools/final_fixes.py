def rep(path, pairs):
    t = open(path, encoding='utf-8').read()
    for a, b in pairs:
        if a not in t:
            print('NOT FOUND', path, a[:50])
            continue
        t = t.replace(a, b)
    open(path, 'w', encoding='utf-8', newline='\n').write(t)

# ch8 : lignes trop longues dans les classes + correction du split du script
rep('chapters/ch8_sprint6.tex', [
    (r"+ created\_at, paye\_le, expire\_le \\ : date", r"+ created\_at, paye\_le \\ + expire\_le : date"),
    (r"+ methode : d17 | flouci | virement", r"+ methode : d17 | flouci \\ + methode : virement"),
    (r"+ methode, reference\_paiement", r"+ methode \\ + reference\_paiement"),
    (r"+ statut : en\_attente | paye \\ + statut : refuse", r"+ statut : en\_attente | paye \\ + statut : refuse"),
])

# ch7 : Notification et autres classes
rep('chapters/ch7_sprint5.tex', [
    (r"+ created\_at, repondu\_at : date", r"+ created\_at, repondu\_at : date"),
])

# ch3 : role et mode_recherche
rep('chapters/ch3_sprint1.tex', [
    (r"+ role : locataire | proprietaire \\ + role : admin", r"+ role : locataire \\ + role : proprietaire | admin"),
])
print('ok')
