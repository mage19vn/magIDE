"""Standalone C++17 reference programs for the approved MAG_BS statements."""
HEADER = r'''#include <bits/stdc++.h>
using namespace std;
using i64 = long long;
using i128 = __int128_t;
// Tim so nguyen dau tien thoa dieu kien don dieu.
template<class Predicate> i64 first_true(i64 left, i64 right, Predicate valid) {
    while (left < right) {
        i64 mid = left + (right-left)/2;
        if (valid(mid)) right=mid; else left=mid+1;
    }
    return left;
}
// left kha thi, right khong kha thi; tim gia tri kha thi cuoi cung.
template<class Predicate> i64 last_true(i64 left, i64 right, Predicate valid) {
    while (right-left > 1) {
        i64 mid=left+(right-left)/2;
        if (valid(mid)) left=mid; else right=mid;
    }
    return left;
}
int main() {
    ios::sync_with_stdio(false); cin.tie(nullptr);
    cout << fixed << setprecision(10);
'''
ARRAY = {
1:r'''auto it=lower_bound(a.begin(),a.end(),x); cout<<(it!=a.end()&&*it==x ? it-a.begin()+1 : -1)<<'\n';''',
2:r'''auto it=lower_bound(a.begin(),a.end(),x); cout<<(it!=a.end()&&*it==x ? it-a.begin()+1 : -1)<<'\n';''',
3:r'''auto lo=lower_bound(a.begin(),a.end(),x),hi=upper_bound(a.begin(),a.end(),x); cout<<(lo==hi ? -1 : hi-a.begin())<<'\n';''',
4:r'''auto it=lower_bound(a.begin(),a.end(),x); cout<<(it==a.end() ? -1 : it-a.begin()+1)<<'\n';''',
5:r'''auto it=upper_bound(a.begin(),a.end(),x); cout<<(it==a.end() ? -1 : it-a.begin()+1)<<'\n';''',
6:r'''cout<<upper_bound(a.begin(),a.end(),x)-lower_bound(a.begin(),a.end(),x)<<'\n';''',
7:r'''i64 right; cin>>right; cout<<upper_bound(a.begin(),a.end(),right)-lower_bound(a.begin(),a.end(),x)<<'\n';''',
8:r'''auto it=upper_bound(a.begin(),a.end(),x); cout<<(it==a.begin() ? -1 : *prev(it))<<'\n';''',
9:r'''auto it=lower_bound(a.begin(),a.end(),x); i64 answer;
if(it==a.begin()) answer=*it; else if(it==a.end()) answer=a.back();
else answer=(x-*prev(it)<=*it-x ? *prev(it) : *it); cout<<answer<<'\n';''',
10:r'''i64 left=0,right=n; while(left<right) { i64 mid=(left+right)/2;
if(a[mid]-(mid+1)<x) left=mid+1; else right=mid; } cout<<x+left<<'\n';''',
}
BODIES = {
11:r'''int t; cin>>t; while(t--) { i64 value; cin>>value;
cout<<last_true(0,value+1,[&](i64 side){return (i128)side*side<=value;})<<'\n'; }''',
12:r'''int n; i64 target; cin>>n>>target; vector<i64>a(n); for(auto &x:a) cin>>x;
i64 high=*min_element(a.begin(),a.end())*target;
cout<<first_true(0,high,[&](i64 time){ i64 count=0; for(i64 period:a) {
count+=time/period; if(count>=target) return true; } return false; })<<'\n';''',
13:r'''int n; i64 target; cin>>n>>target; vector<i64>a(n); for(auto &x:a) cin>>x;
cout<<last_true(0,*max_element(a.begin(),a.end())+1,[&](i64 length){i64 count=0;
for(i64 value:a) {count+=value/length; if(count>=target) return true;} return false;})<<'\n';''',
14:r'''int n,k; cin>>n>>k; vector<i64>a(n); for(auto &x:a) cin>>x; sort(a.begin(),a.end());
cout<<last_true(0,a.back()-a.front()+1,[&](i64 distance){int used=1;i64 last=a[0];
for(int i=1;i<n;i++) if(a[i]-last>=distance){last=a[i];if(++used>=k)return true;}
return used>=k;})<<'\n';''',
15:r'''int n,days; cin>>n>>days; vector<i64>a(n);for(auto &x:a)cin>>x;
cout<<first_true(*max_element(a.begin(),a.end()),accumulate(a.begin(),a.end(),0LL),[&](i64 capacity){
int count=1;i64 load=0;for(i64 weight:a){if(load+weight>capacity){count++;load=0;}load+=weight;}
return count<=days;})<<'\n';''',
16:r'''int n;i64 hours;cin>>n>>hours;vector<i64>a(n);for(auto &x:a)cin>>x;
cout<<first_true(1,*max_element(a.begin(),a.end()),[&](i64 speed){i64 used=0;
for(i64 value:a){used+=(value+speed-1)/speed;if(used>hours)return false;}return true;})<<'\n';''',
17:r'''int t;cin>>t;while(t--){long double area;cin>>area;long double lo=0,hi=max(1.0L,area);
for(int step=0;step<120;step++){long double mid=(lo+hi)/2;if(mid*mid>=area)hi=mid;else lo=mid;}
cout<<(lo+hi)/2<<'\n';}''',
18:r'''int n;i64 target;cin>>n>>target;vector<long double>a(n);for(auto &x:a)cin>>x;
long double lo=0,hi=*max_element(a.begin(),a.end());
for(int step=0;step<120;step++){long double mid=(lo+hi)/2;i64 count=0;
for(auto value:a){long double pieces=floorl(value/mid);if(pieces>=target-count){count=target;break;}count+=(i64)pieces;}
if(count>=target)lo=mid;else hi=mid;}cout<<lo<<'\n';''',
19:r'''int t;cin>>t;while(t--){long double energy;cin>>energy;long double lo=0,hi=10000;
for(int step=0;step<120;step++){long double mid=(lo+hi)/2;
if(mid*mid*mid+mid>=energy)hi=mid;else lo=mid;}cout<<(lo+hi)/2<<'\n';}''',
20:r'''int n;long double volume;cin>>n>>volume;vector<pair<long double,long double>>a(n);
long double lo=0,hi=1e30L;for(auto &[start,rate]:a){cin>>start>>rate;hi=min(hi,start+volume/rate);}
for(int step=0;step<120;step++){long double mid=(lo+hi)/2,water=0;
for(auto [start,rate]:a)if(mid>start){water+=(mid-start)*rate;if(water>=volume)break;}
if(water>=volume)hi=mid;else lo=mid;}cout<<hi<<'\n';''',
21:r'''int t;cin>>t;while(t--){i64 material;cin>>material;
cout<<last_true(0,2000000000LL,[&](i64 n){return (i128)n*(n+1)/2<=material;})<<'\n';}''',
22:r'''int t;cin>>t;while(t--){i64 material;cin>>material;
cout<<last_true(0,1000000000LL,[&](i64 n){return 2*(i128)n*(n+1)<=material;})<<'\n';}''',
23:r'''int t;cin>>t;while(t--){i64 perimeter,area;cin>>perimeter>>area;i64 half=perimeter/2,limit=half/2;
if((i128)limit*(half-limit)<area){cout<<-1<<'\n';continue;}
i64 width=first_true(1,limit,[&](i64 x){return (i128)x*(half-x)>=area;});
cout<<width<<' '<<half-width<<'\n';}''',
24:r'''int t;cin>>t;while(t--){i64 a,b,area;cin>>a>>b>>area;
cout<<first_true(0,1000000000LL,[&](i64 width){return 2*(i128)width*(a+b)+4*(i128)width*width>=area;})<<'\n';}''',
25:r'''int t;cin>>t;while(t--){i64 a,b,k;cin>>a>>b>>k;i64 common=a/gcd(a,b)*b;
cout<<first_true(0,min(a,b)*k,[&](i64 day){return day/a+day/b-day/common>=k;})<<'\n';}''',
}


def cpp_source(source):
    if source in ARRAY:
        body='int n,q; cin>>n>>q; vector<i64>a(n); for(auto &value:a)cin>>value; while(q--){i64 x;cin>>x;\n'+ARRAY[source]+'\n}'
    else:
        body=BODIES[source]
    return HEADER + body + '\nreturn 0;\n}\n'
