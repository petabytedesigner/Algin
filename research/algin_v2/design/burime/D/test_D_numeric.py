from decimal import Decimal as D
p,a=D('1.10000'),D('.00100'); l,h=p-D('.20')*a,p+D('.20')*a
n=0
for side, vals in [('LONG',['1.10020','1.10009','1.10008','1.10007','1.10000','1.10021']), ('SHORT',['1.09980','1.09991','1.09992','1.09993','1.10000','1.09979'])]:
 for x,expected in zip(vals,[True,True,True,False,False,False]):
  x=D(x); d=(h-x)/(h-l) if side=='LONG' else (x-l)/(h-l); assert (0<=d<=D('.30'))==expected; n+=1
for side,cases in [('LONG',[('1.09999','1.10006',True),('1.09999','1.10005',False),('1.10003','1.10006',False),('1.09999','1.09999',False)]),('SHORT',[('1.10001','1.09994',True),('1.10001','1.09995',False),('1.09997','1.09994',False),('1.10001','1.10001',False)])]:
 for prev, close, expected in cases:
  prev,close=D(prev),D(close); b=D('.05')*a; assert ((prev<=p and close>p+b) if side=='LONG' else (prev>=p and close<p-b))==expected; n+=1
def grade(x):return 'A' if x>=80 else 'B' if x>=60 else 'C' if x>=40 else 'D'
for x,g in [('39.999','D'),('40','C'),('59.999','C'),('60','B'),('79.999','B'),('80','A')]:assert grade(D(x))==g;n+=1
print('Numeric boundary assertions passed:',n)
