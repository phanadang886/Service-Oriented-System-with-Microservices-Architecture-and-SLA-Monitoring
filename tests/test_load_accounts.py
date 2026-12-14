"""Checks the login split for Locust users.

Two virtual users that share one account also share its slots. The second
one then books a slot the first already holds and the run reports 409s that
look like contention but are a test-data bug.
"""
from load.accounts import account_for


def test_each_running_user_gets_its_own_account():
    users = [{'email': f'load{i:03d}@load.example.com'} for i in range(5)]
    chosen = [account_for(index, users)['email'] for index in range(5)]
    assert chosen == [f'load{i:03d}@load.example.com' for i in range(5)]
    assert len(set(chosen)) == 5


def test_accounts_wrap_only_after_the_pool_is_exhausted():
    users = [{'email': 'a@load.example.com'}, {'email': 'b@load.example.com'}]
    assert account_for(2, users)['email'] == 'a@load.example.com'
    assert account_for(3, users)['email'] == 'b@load.example.com'


def test_more_users_than_accounts_is_an_error_not_a_silent_share():
    users = [{'email': 'a@load.example.com'}]
    try:
        account_for(1, users, strict=True)
    except ValueError as error:
        assert 'account' in str(error).lower()
    else:
        raise AssertionError('sharing one account must be rejected in strict mode')
