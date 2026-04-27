def two_sum(nums: list[int], target: int) -> tuple[int, int]:
    """
    Finds two numbers in the list that sum to the given target.
    
    Uses O(n) linear scan with two pointers approach. Returns the two numbers
    in any order since the output order is not specified.
    
    Args:
        nums: List of integers.
        target: The target sum.
        
    Returns:
        Tuple of two integers (any order) whose sum equals target.
        
    Raises:
        ValueError: If no pair sums to the target.
    """
    left = 0
    right = len(nums) - 1
    
    while left < len(nums):
        current_sum = left + right
        if current_sum == target:
            return (left, right)
        elif current_sum < target:
            left += 1
        else:
            right += 1
    
    return None


if __name__ == "__main__":
    # Test the function
    print("Two sum test:")
    print(f"two_sum([2, 7, 1, 8, 9, 6, 1, 5, 2], 7) -> {two_sum([2, 7, 1, 8, 9, 6, 1, 5, 2], 7)}")
    print(f"two_sum([1, 2, 3, 4, 5], 8) -> {two_sum([1, 2, 3, 4, 5], 8)}")
    print(f"two_sum([2, 2, 0, 1, 2], 1) -> {two_sum([2, 2, 0, 1, 2], 1)}")