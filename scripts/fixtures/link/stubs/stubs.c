/* The text-stub fixture (docs/self-hosting.md §6.29, scripts/linkdiff.sh):
 * every symbol the stubs here give an arm64 link, as ld-1115.7.3 binds
 * them. Linked against the stubs and compared with cc's link, never run:
 * the libraries they describe do not exist. undefined.txt lists the
 * symbols ld leaves undefined, each of which both linkers must refuse. */
extern int t_both_a(void), t_both_p(void), t_e_a(void), t_multi(void),
    t_sub_e(void), t_sub_b_p(void), t_multie(void), t_me_p(void), t_disk(void),
    t_dsub(void);

int main(void)
{
    return t_both_a() + t_both_p() + t_e_a() + t_multi() + t_sub_e() + t_sub_b_p() +
        t_multie() + t_me_p() + t_disk() + t_dsub();
}
